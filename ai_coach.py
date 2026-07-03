"""
RaceCoach AI Coach — v0.1

Gerencia um container Docker isolado do Ollama e analisa telemetria por volta.

Container : racecoach_ollama
Porta     : 11435  (isolado — não conflita com outros Ollamas)
Volume    : racecoach_ollama_data  (modelos persistem entre sessões)
Modelo    : qwen2.5:3b  (~1.9 GB VRAM, bom raciocínio, suporta LoRA)
"""

import grp
import json
import queue
import sqlite3
import subprocess
import threading
import time
from datetime import datetime

import requests

from log_setup import get_logger

log = get_logger("AICoach")

# ── Configuração do container ────────────────────────────────────────

CONTAINER_NAME  = "racecoach_ollama"
VOLUME_NAME     = "racecoach_ollama_data"
HOST_PORT       = 11435
OLLAMA_BASE     = f"http://localhost:{HOST_PORT}"
MODEL           = "qwen2.5:3b"

# Imagem Intel IPEX-LLM — suporta Arc via Level Zero / SYCL
_INTEL_IMAGE    = "intelanalytics/ipex-llm-inference-cpp-xpu:latest"
_OLLAMA_IMAGE   = "ollama/ollama"


def _gid(group: str) -> str | None:
    """Retorna GID do grupo ou None se não existir no sistema."""
    try:
        return str(grp.getgrnam(group).gr_gid)
    except KeyError:
        return None


def _build_intel_cmd() -> list[str]:
    """Monta o docker run para Intel Arc (Level Zero / SYCL)."""
    render_gid = _gid("render")
    video_gid  = _gid("video")

    cmd = [
        "docker", "run", "-d",
        "--name",      CONTAINER_NAME,
        "--shm-size",  "2g",
        "-e", "OLLAMA_HOST=0.0.0.0:11434",
        "-e", "OLLAMA_NUM_GPU=999",
        "-e", "ZES_ENABLE_SYSMAN=1",
        "-e", "SYCL_DEVICE_FILTER=level_zero:gpu",
        "-e", "ZE_AFFINITY_MASK=0",
        "-e", "DEVICE=Arc",
        "-e", "OLLAMA_MAX_LOADED_MODELS=1",
        "-e", "OLLAMA_NUM_PARALLEL=1",
        "-e", "OLLAMA_INTEL_GPU=true",
        "--device", "/dev/dri/renderD128:/dev/dri/renderD128",
    ]
    if render_gid:
        cmd += ["--group-add", render_gid]
    if video_gid:
        cmd += ["--group-add", video_gid]
    cmd += [
        "-p", f"{HOST_PORT}:11434",
        "-v", f"{VOLUME_NAME}:/root/.ollama",
        "--restart", "no",
        _INTEL_IMAGE,
        "/bin/bash", "-c", "cd /root && init-ollama && ./ollama serve",
    ]
    return cmd


# CPU fallback — imagem padrão Ollama, sem requisito de GPU
DOCKER_RUN_CPU = [
    "docker", "run", "-d",
    "--name",    CONTAINER_NAME,
    "-p",        f"{HOST_PORT}:11434",
    "-v",        f"{VOLUME_NAME}:/root/.ollama",
    "--restart", "no",
    _OLLAMA_IMAGE,
]

# ── System prompt ────────────────────────────────────────────────────

SYSTEM_PROMPT = (
    "Você é um engenheiro de corridas e coach de pilotagem experiente em GT3. "
    "Analisa dados de telemetria do Assetto Corsa e fornece feedback objetivo e acionável. "
    "Responda SEMPRE em português brasileiro. Seja direto e conciso (máximo 180 palavras). "
    "Estruture em: 1) Pilotagem (técnica do piloto) 2) Setup (o que ajustar no carro). "
    "Cite valores específicos dos dados. Não repita o contexto dado."
)


# ────────────────────────────────────────────────────────────────────

class AICoach:
    """
    Gerencia o container Ollama e processa análises de volta em background.
    Thread-safe: queue alimentada pelo launcher, worker consome em paralelo.
    """

    def __init__(self):
        self._queue   : queue.Queue = queue.Queue()
        self._ready   : bool        = False
        self._gpu     : bool        = True
        self._thread  = threading.Thread(target=self._worker, daemon=True, name="ai-coach")
        self._thread.start()

    # ── Interface pública ────────────────────────────────────────────

    @property
    def ready(self) -> bool:
        return self._ready

    def start_container(self) -> bool:
        """
        Inicia o container Docker isolado.
        Chamado pelo launcher na inicialização.
        Retorna True se pronto para usar.
        """
        log.info("Verificando container Docker…")

        # Já rodando?
        if self._container_running():
            log.info("Container já está ativo.")
        else:
            # Remover container parado com mesmo nome (leftover de sessão anterior)
            subprocess.run(["docker", "rm", "-f", CONTAINER_NAME], capture_output=True)

            # 1ª tentativa: Intel Arc (Level Zero / SYCL)
            intel_cmd = _build_intel_cmd()
            import os
            has_dri = os.path.exists("/dev/dri/renderD128")
            if has_dri:
                log.info("Tentando iniciar com Intel Arc (IPEX-LLM)…")
                result = subprocess.run(intel_cmd, capture_output=True)
                if result.returncode == 0:
                    self._gpu = True
                else:
                    log.warning("Intel Arc falhou (%s) — iniciando em CPU.",
                                result.stderr.decode().strip()[:120])
                    self._gpu = False
            else:
                log.info("/dev/dri/renderD128 não encontrado — pulando GPU Intel.")
                self._gpu = False
                result = type("R", (), {"returncode": 1})()  # força fallback

            # 2ª tentativa: CPU puro (funciona em qualquer máquina)
            if not self._gpu:
                result = subprocess.run(DOCKER_RUN_CPU, capture_output=True)

            if result.returncode != 0:
                log.error("Falha ao iniciar container: %s", result.stderr.decode().strip())
                return False

            log.info("Container '%s' iniciado (%s).", CONTAINER_NAME,
                     "Intel Arc GPU" if self._gpu else "CPU")

        # Aguardar Ollama responder (até 30s)
        if not self._wait_ollama(timeout=30):
            log.error("Timeout aguardando Ollama responder na porta %d.", HOST_PORT)
            return False

        # Garantir que o modelo existe (faz pull se necessário)
        self._ensure_model()
        self._ready = True
        log.info("Pronto — modelo %s (%s).", MODEL, "GPU" if self._gpu else "CPU")
        return True

    def stop_container(self):
        """Para e remove o container. Chamado pelo launcher no shutdown."""
        if not self._container_running():
            return
        log.info("Parando container '%s'…", CONTAINER_NAME)
        subprocess.run(["docker", "stop", "--time", "5", CONTAINER_NAME], capture_output=True)
        subprocess.run(["docker", "rm", CONTAINER_NAME], capture_output=True)
        self._ready = False
        log.info("Container encerrado.")

    def queue_lap(self, db_path: str, lap: int):
        """Enfileira análise de uma volta (não bloqueia)."""
        if self._ready:
            self._queue.put((db_path, lap))

    def analyze_now(self, db_path: str, lap: int) -> dict:
        """
        Análise síncrona para o analyzer (pode bloquear ~5-15s).
        Retorna dict com insight e metadados.
        """
        if not self._ready:
            return {"error": "AI Coach não está pronto. Verifique se o Docker está ativo."}
        return self._analyze(db_path, lap, store=True)

    def status(self) -> dict:
        return {
            "ready":     self._ready,
            "model":     MODEL,
            "container": CONTAINER_NAME,
            "port":      HOST_PORT,
            "gpu":       self._gpu,
            "queue_len": self._queue.qsize(),
        }

    # ── Worker background ────────────────────────────────────────────

    def _worker(self):
        while True:
            db_path, lap = self._queue.get()
            try:
                self._analyze(db_path, lap, store=True)
            except Exception as e:
                log.error("Erro na análise volta %d: %s", lap, e)
            finally:
                self._queue.task_done()

    # ── Docker helpers ───────────────────────────────────────────────

    def _container_running(self) -> bool:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", CONTAINER_NAME],
            capture_output=True, text=True
        )
        return result.returncode == 0 and result.stdout.strip() == "true"

    def _wait_ollama(self, timeout: int = 30) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=2)
                if r.status_code == 200:
                    return True
            except Exception:
                pass
            time.sleep(1)
        return False

    def _ensure_model(self):
        """Verifica se o modelo existe; faz pull se não existir."""
        try:
            r = requests.get(f"{OLLAMA_BASE}/api/tags", timeout=5)
            models = [m["name"] for m in r.json().get("models", [])]
            short  = MODEL.split(":")[0]
            if any(short in m for m in models):
                return
        except Exception:
            pass

        log.info("Baixando modelo %s (primeira execução)…", MODEL)
        try:
            last_pct = -1
            with requests.post(
                f"{OLLAMA_BASE}/api/pull",
                json={"name": MODEL, "stream": True},
                stream=True,
                timeout=600
            ) as resp:
                for line in resp.iter_lines():
                    if line:
                        try:
                            d      = json.loads(line)
                            status = d.get("status", "")
                            total  = d.get("total", 0)
                            compl  = d.get("completed", 0)
                            if total > 0:
                                pct = int(compl / total * 100)
                                # Loga a cada 20% para não encher o arquivo
                                if pct >= last_pct + 20:
                                    log.info("Pull %s: %d%%", MODEL, pct)
                                    last_pct = pct
                            elif status and status not in ("pulling manifest",):
                                log.debug("Pull status: %s", status)
                        except Exception:
                            pass
            log.info("Modelo %s pronto.", MODEL)
        except Exception as e:
            log.error("Erro no pull do modelo: %s", e)

    # ── Análise ──────────────────────────────────────────────────────

    def _analyze(self, db_path: str, lap: int, store: bool = False) -> dict:
        stats = self._compute_stats(db_path, lap)
        if not stats:
            return {"error": f"Sem dados para a volta {lap}."}

        prompt  = self._build_prompt(stats)
        insight = self._call_ollama(prompt)

        if not insight:
            return {"error": "Sem resposta do modelo. Tente novamente."}

        result = {
            "lap":        lap,
            "model":      MODEL,
            "created_at": datetime.now().isoformat(),
            "insight":    insight,
            "stats":      stats,
        }

        if store:
            try:
                with sqlite3.connect(db_path) as con:
                    con.execute(
                        "INSERT INTO ai_insights (lap, created_at, model, insight) VALUES (?,?,?,?)",
                        (lap, result["created_at"], MODEL, insight)
                    )
                    con.commit()
            except Exception as e:
                log.error("Erro ao salvar insight (volta %d): %s", lap, e)

        return result

    def _compute_stats(self, db_path: str, lap: int) -> dict | None:
        """Agrega estatísticas da volta do SQLite para alimentar o prompt."""
        try:
            with sqlite3.connect(db_path) as con:
                con.row_factory = sqlite3.Row

                # Verifica se tem colunas novas (sessões recentes)
                cols = {r[1] for r in con.execute("PRAGMA table_info(telemetry)").fetchall()}
                has_physics = "wl_fl" in cols

                # Metadados da sessão
                sess = con.execute(
                    "SELECT car, track FROM session LIMIT 1"
                ).fetchone()

                # Tempo da volta
                time_ms = con.execute(
                    "SELECT MAX(time_ms) FROM telemetry WHERE lap=?", (lap,)
                ).fetchone()[0] or 0

                # Estatísticas base
                base = con.execute("""
                    SELECT
                        AVG(speed)    AS avg_spd,
                        MAX(speed)    AS max_spd,
                        MIN(speed)    AS min_spd,
                        MAX(ABS(g_lat))  AS max_glat,
                        MAX(ABS(g_long)) AS max_glong,
                        AVG(throttle) AS avg_thr,
                        AVG(brake)    AS avg_brk,
                        AVG(ABS(steer)) AS avg_steer
                    FROM telemetry WHERE lap=?
                """, (lap,)).fetchone()

                result = {
                    "car":      dict(sess)["car"]   if sess else "?",
                    "track":    dict(sess)["track"]  if sess else "?",
                    "lap":      lap,
                    "lap_time": _fmt_ms(time_ms),
                    "avg_speed": round(base["avg_spd"] or 0, 1),
                    "max_speed": round(base["max_spd"] or 0, 1),
                    "min_speed": round(base["min_spd"] or 0, 1),
                    "max_g_lat": round(base["max_glat"] or 0, 2),
                    "max_g_lon": round(base["max_glong"] or 0, 2),
                    "avg_throttle_pct": round((base["avg_thr"] or 0) * 100, 1),
                    "avg_brake_pct":    round((base["avg_brk"] or 0) * 100, 1),
                }

                if has_physics:
                    phys = con.execute("""
                        SELECT
                            AVG(ti_fl) AS ti_fl, AVG(ti_fr) AS ti_fr,
                            AVG(ti_rl) AS ti_rl, AVG(ti_rr) AS ti_rr,
                            AVG(to_fl) AS to_fl, AVG(to_fr) AS to_fr,
                            AVG(to_rl) AS to_rl, AVG(to_rr) AS to_rr,
                            AVG(press_fl) AS p_fl, AVG(press_fr) AS p_fr,
                            AVG(press_rl) AS p_rl, AVG(press_rr) AS p_rr,
                            MAX(bkt_fl) AS bkt_fl_max, MAX(bkt_fr) AS bkt_fr_max,
                            MAX(bkt_rl) AS bkt_rl_max, MAX(bkt_rr) AS bkt_rr_max,
                            AVG(brake_bias) AS brake_bias,
                            MAX(ABS(yaw_rate)) AS max_yaw,
                            MAX(slip_fl) AS slip_fl_max,
                            MAX(slip_rl) AS slip_rl_max,
                            AVG(surf_grip) AS surf_grip,
                            AVG(wind_spd)  AS wind_spd,
                            AVG(air_temp)  AS air_temp,
                            AVG(road_temp) AS road_temp,
                            AVG(fuel)      AS fuel_avg,
                            MAX(ABS(wl_fl - wl_fr)) AS wl_lat_transfer,
                            MAX(ABS(wl_fl - wl_rl)) AS wl_lon_transfer
                        FROM telemetry WHERE lap=?
                    """, (lap,)).fetchone()
                    p = dict(phys)
                    result.update({
                        "tyre_temp_inner":  [round(p["ti_fl"] or 0,1), round(p["ti_fr"] or 0,1),
                                             round(p["ti_rl"] or 0,1), round(p["ti_rr"] or 0,1)],
                        "tyre_temp_outer":  [round(p["to_fl"] or 0,1), round(p["to_fr"] or 0,1),
                                             round(p["to_rl"] or 0,1), round(p["to_rr"] or 0,1)],
                        "tyre_pressure":    [round(p["p_fl"] or 0,1), round(p["p_fr"] or 0,1),
                                             round(p["p_rl"] or 0,1), round(p["p_rr"] or 0,1)],
                        "brake_temp_max":   [round(p["bkt_fl_max"] or 0,0), round(p["bkt_fr_max"] or 0,0),
                                             round(p["bkt_rl_max"] or 0,0), round(p["bkt_rr_max"] or 0,0)],
                        "brake_bias_pct":   round(p["brake_bias"] or 0, 1),
                        "max_yaw_rate":     round(p["max_yaw"] or 0, 3),
                        "max_slip_front":   round(p["slip_fl_max"] or 0, 3),
                        "max_slip_rear":    round(p["slip_rl_max"] or 0, 3),
                        "surface_grip":     round(p["surf_grip"] or 0, 2),
                        "wind_speed_ms":    round(p["wind_spd"] or 0, 1),
                        "air_temp_c":       round(p["air_temp"] or 0, 1),
                        "road_temp_c":      round(p["road_temp"] or 0, 1),
                        "fuel_avg_l":       round(p["fuel_avg"] or 0, 1),
                        "weight_transfer_lateral_N":     round(p["wl_lat_transfer"] or 0, 0),
                        "weight_transfer_longitudinal_N": round(p["wl_lon_transfer"] or 0, 0),
                    })

            return result
        except Exception as e:
            log.error("Erro ao calcular stats (volta %d): %s", lap, e)
            return None

    def _build_prompt(self, s: dict) -> str:
        lines = [
            f"Carro: {s['car']} | Pista: {s['track']}",
            f"Volta {s['lap']} — Tempo: {s['lap_time']}",
            f"Velocidade: média {s['avg_speed']} km/h, máx {s['max_speed']} km/h, mín {s['min_speed']} km/h",
            f"G-force: lateral máx {s['max_g_lat']}G, longitudinal máx {s['max_g_lon']}G",
            f"Throttle médio: {s['avg_throttle_pct']}% | Freio médio: {s['avg_brake_pct']}%",
        ]

        if "tyre_temp_inner" in s:
            ti = s["tyre_temp_inner"]
            to = s["tyre_temp_outer"]
            pr = s["tyre_pressure"]
            bt = s["brake_temp_max"]
            lines += [
                f"Temp pneu interior °C: FL={ti[0]} FR={ti[1]} RL={ti[2]} RR={ti[3]}",
                f"Temp pneu exterior °C: FL={to[0]} FR={to[1]} RL={to[2]} RR={to[3]}",
                f"Pressão pneus (PSI): FL={pr[0]} FR={pr[1]} RL={pr[2]} RR={pr[3]}",
                f"Temp freio máx °C: FL={bt[0]} FR={bt[1]} RL={bt[2]} RR={bt[3]}",
                f"Brake bias: {s['brake_bias_pct']}%",
                f"Yaw rate máx: {s['max_yaw_rate']} rad/s | Slip dianteiro máx: {s['max_slip_front']} | Traseiro: {s['max_slip_rear']}",
                f"Transferência de peso lateral máx: {s['weight_transfer_lateral_N']} N | longitudinal máx: {s['weight_transfer_longitudinal_N']} N",
                f"Aderência da pista: {s['surface_grip']} | Vento: {s['wind_speed_ms']} m/s",
                f"Temp ar: {s['air_temp_c']}°C | Temp pista: {s['road_temp_c']}°C | Combustível médio: {s['fuel_avg_l']} L",
            ]

        return "\n".join(lines)

    def _call_ollama(self, prompt: str) -> str:
        try:
            r = requests.post(
                f"{OLLAMA_BASE}/api/generate",
                json={
                    "model":  MODEL,
                    "prompt": prompt,
                    "system": SYSTEM_PROMPT,
                    "stream": False,
                    "options": {
                        "temperature": 0.4,
                        "num_predict": 280,
                    },
                },
                timeout=90,
            )
            r.raise_for_status()
            return r.json().get("response", "").strip()
        except Exception as e:
            log.error("Erro na chamada Ollama: %s", e)
            return ""


# ── Utilitário ───────────────────────────────────────────────────────

def _fmt_ms(ms: int) -> str:
    if not ms or ms <= 0:
        return "--:--.---"
    m = int(ms) // 60000
    s = (int(ms) % 60000) / 1000.0
    return f"{m}:{s:06.3f}"
