"""
RaceCoach Realtime Monitor — v0.2

Monitora telemetria pacote a pacote e emite mensagens de alerta/feedback.
Completamente isolado: recebe dict, emite strings via callback.
Não sabe nada sobre voz, AI, banco de dados ou UI.

Suporta PT-BR e EN-US — selecionado por settings["voice_lang"].
Mensagens já estão em ambos os idiomas (sem tradução em tempo real).

Thresholds configuráveis em settings.json → voice_thresholds
Cooldowns por categoria evitam spam — mesmo alerta só repete após N segundos.
"""

import time
from typing import Callable

from log_setup import get_logger

log = get_logger("Monitor")

# ── Thresholds padrão para GT3 ───────────────────────────────────────────────
_DEFAULTS = {
    # Pneus — temperatura (°C)
    "tyre_temp_warn":     98,    # aviso
    "tyre_temp_critical": 108,   # crítico
    "tyre_temp_cold":     55,    # pneu ainda frio

    # Pneus — pressão (PSI)
    "tyre_press_low":     24.5,
    "tyre_press_high":    32.0,

    # Freios — temperatura (°C)
    "brake_temp_warn":    620,
    "brake_temp_critical":800,

    # Dinâmica — oversteer (yaw rate rad/s)
    "oversteer_yaw":      0.75,

    # Pneu — slip ratio
    "slip_warn":          0.18,

    # Cooldowns (segundos) — tempo mínimo entre alertas da mesma categoria
    "cooldown_tyre_temp":  50,
    "cooldown_tyre_press": 90,
    "cooldown_brake":      40,
    "cooldown_oversteer":  20,
    "cooldown_slip":       20,
    "cooldown_improve":    15,
}


# ── Mensagens bilíngues ──────────────────────────────────────────────────────
# Cada entrada é (pt-BR, en-US). Parâmetros via .format(**kwargs).
_MSG = {
    "tyre_hot_crit":     ("Atenção, pneu {roda} em temperatura crítica, {temp} graus.",
                          "Warning, {roda} tyre at critical temperature, {temp} degrees."),
    "tyre_hot_warn":     ("Pneu {roda} esquentando, {temp} graus.",
                          "{roda} tyre heating up, {temp} degrees."),
    "tyre_cooling":      ("Pneus estabilizando, temperatura voltando ao normal.",
                          "Tyres stabilising, temperature returning to normal."),
    "tyre_cold":         ("Pneu {roda} ainda frio. Aquecendo.",
                          "{roda} tyre still cold. Warming up."),
    "tyre_warmed":       ("Pneus na janela de temperatura. Pode atacar.",
                          "Tyres in temperature window. You can push."),
    "press_low":         ("Pressão baixa no pneu {roda}, {psi} PSI.",
                          "Low pressure on {roda} tyre, {psi} PSI."),
    "press_high":        ("Pressão alta no pneu {roda}, {psi} PSI.",
                          "High pressure on {roda} tyre, {psi} PSI."),
    "brake_crit":        ("Freio {roda} em temperatura crítica, {temp} graus. Reduza a intensidade.",
                          "{roda} brake at critical temperature, {temp} degrees. Reduce braking."),
    "brake_warn":        ("Freio {roda} aquecendo, {temp} graus.",
                          "{roda} brake heating, {temp} degrees."),
    "brake_cooling":     ("Freios resfriando, temperatura controlada.",
                          "Brakes cooling, temperature under control."),
    "oversteer":         ("Oversteer. Suavize a entrada de acelerador.",
                          "Oversteer. Ease the throttle application."),
    "oversteer_recover": ("Bom controle do carro.",
                          "Good car control."),
    "slip_rear":         ("Patinação traseira detectada. Reduza o acelerador.",
                          "Rear wheel spin detected. Lift the throttle."),
    "lap_improve":       ("Nova melhor volta! Ganhou {delta} segundos.",
                          "New fastest lap! You gained {delta} seconds."),
    "sector_improve":    ("Setor {num} mais rápido, ganhou {delta} segundos.",
                          "Sector {num} personal best, {delta} seconds gained."),
}

# Nomes de roda por idioma
_WHEEL = {
    "pt-BR": ["dianteiro esquerdo", "dianteiro direito",
               "traseiro esquerdo",  "traseiro direito"],
    "en-US": ["front left", "front right",
               "rear left",  "rear right"],
}


class RealtimeMonitor:
    """
    Recebe pacotes de telemetria, detecta condições relevantes e chama
    on_message(text) quando algo precisa ser comunicado ao piloto.

    Uso:
        monitor = RealtimeMonitor(settings, on_message=voice.speak)
        # em cada pacote UDP:
        monitor.check(d)
    """

    def __init__(
        self,
        settings: dict | None = None,
        on_message: Callable[[str], None] | None = None,
        on_priority: Callable[[str], None] | None = None,
    ):
        cfg        = settings or {}
        th         = {**_DEFAULTS, **(cfg.get("voice_thresholds") or {})}
        self._th   = th
        self._lang = cfg.get("voice_lang", "pt-BR")
        self._li   = 0 if self._lang == "pt-BR" else 1   # índice na tupla
        self._on   = on_message  or (lambda t: log.info(t))
        self._prio = on_priority or self._on   # mesma função se não diferenciar
        self._wheels = _WHEEL.get(self._lang, _WHEEL["pt-BR"])

        # Último disparo por categoria (timestamp)
        self._last: dict[str, float] = {}

        # Estado anterior para detectar melhoria
        self._prev_best_lap   : int   = 0
        self._prev_best_sector: dict  = {}   # {sector_idx: ms}
        self._tyre_was_hot    : bool  = False
        self._tyre_was_cold   : bool  = False
        self._brake_was_hot   : bool  = False
        self._oversteer_count : int   = 0    # contagem de frames com oversteer

    # ── Ponto de entrada ─────────────────────────────────────────────

    def check(self, d: dict):
        """Chamado a cada pacote UDP (~20Hz). Thread-safe (só leitura de d)."""
        try:
            self._check_tyres(d)
            self._check_brakes(d)
            self._check_oversteer(d)
            self._check_slip(d)
            self._check_improvements(d)
        except Exception as e:
            log.error("Erro interno no check: %s", e)

    # ── Helpers ──────────────────────────────────────────────────────

    def _say(self, key: str, **kwargs) -> str:
        """Retorna a mensagem no idioma correto e substitui os parâmetros."""
        tpl = _MSG.get(key, ("", ""))[self._li]
        return tpl.format(**kwargs) if kwargs else tpl

    def _join(self, items: list) -> str:
        """Une lista de rodas com ' and ' (EN) ou ' e ' (PT)."""
        sep = " and " if self._lang == "en-US" else " e "
        if len(items) == 1:
            return items[0]
        return sep.join(items[:-1]) + sep + items[-1] if len(items) > 1 else ""

    # ── Verificações ─────────────────────────────────────────────────

    def _check_tyres(self, d: dict):
        temps_i = d.get("sm_tyre_temp_inner") or []
        temps_o = d.get("sm_tyre_temp_outer") or []
        press   = d.get("sm_tyre_pressure")   or []

        if len(temps_i) < 4 or len(temps_o) < 4:
            return

        temps = [(temps_i[i] + temps_o[i]) / 2 for i in range(4)]
        max_temp  = max(temps)
        hot_roda  = [self._wheels[i] for i in range(4) if temps[i] >= self._th["tyre_temp_critical"]]
        warn_roda = [self._wheels[i] for i in range(4) if self._th["tyre_temp_warn"] <= temps[i] < self._th["tyre_temp_critical"]]
        cold_roda = [self._wheels[i] for i in range(4) if temps[i] < self._th["tyre_temp_cold"]]

        if hot_roda and self._cooldown_ok("tyre_hot", self._th["cooldown_tyre_temp"]):
            self._prio(self._say("tyre_hot_crit", roda=self._join(hot_roda), temp=int(max_temp)))
            self._tyre_was_hot = True
        elif warn_roda and self._cooldown_ok("tyre_warn", self._th["cooldown_tyre_temp"]):
            self._on(self._say("tyre_hot_warn", roda=self._join(warn_roda), temp=int(max_temp)))
            self._tyre_was_hot = True
        elif self._tyre_was_hot and max_temp < self._th["tyre_temp_warn"] - 5:
            if self._cooldown_ok("tyre_cool", self._th["cooldown_improve"]):
                self._on(self._say("tyre_cooling"))
                self._tyre_was_hot = False

        if cold_roda and self._cooldown_ok("tyre_cold", self._th["cooldown_tyre_temp"] * 2):
            self._on(self._say("tyre_cold", roda=self._join(cold_roda)))
            self._tyre_was_cold = True
        elif self._tyre_was_cold and not cold_roda:
            if self._cooldown_ok("tyre_warmed", self._th["cooldown_improve"]):
                self._on(self._say("tyre_warmed"))
                self._tyre_was_cold = False

        if len(press) >= 4:
            low_roda  = [self._wheels[i] for i in range(4) if press[i] < self._th["tyre_press_low"] and press[i] > 5]
            high_roda = [self._wheels[i] for i in range(4) if press[i] > self._th["tyre_press_high"]]

            if low_roda and self._cooldown_ok("tyre_press_low", self._th["cooldown_tyre_press"]):
                psi = min(press[i] for i in range(4) if press[i] > 5)
                self._on(self._say("press_low", roda=self._join(low_roda), psi=f"{psi:.1f}"))

            if high_roda and self._cooldown_ok("tyre_press_high", self._th["cooldown_tyre_press"]):
                self._on(self._say("press_high", roda=self._join(high_roda), psi=f"{max(press):.1f}"))

    def _check_brakes(self, d: dict):
        temps = d.get("sm_brake_temp") or []
        if len(temps) < 4:
            return

        max_temp  = max(temps)
        crit_roda = [self._wheels[i] for i in range(4) if temps[i] >= self._th["brake_temp_critical"]]
        warn_roda = [self._wheels[i] for i in range(4) if self._th["brake_temp_warn"] <= temps[i] < self._th["brake_temp_critical"]]

        if crit_roda and self._cooldown_ok("brake_crit", self._th["cooldown_brake"]):
            self._prio(self._say("brake_crit", roda=self._join(crit_roda), temp=int(max_temp)))
            self._brake_was_hot = True
        elif warn_roda and self._cooldown_ok("brake_warn", self._th["cooldown_brake"]):
            self._on(self._say("brake_warn", roda=self._join(warn_roda), temp=int(max_temp)))
            self._brake_was_hot = True
        elif self._brake_was_hot and max_temp < self._th["brake_temp_warn"] - 50:
            if self._cooldown_ok("brake_cool", self._th["cooldown_improve"]):
                self._on(self._say("brake_cooling"))
                self._brake_was_hot = False

    def _check_oversteer(self, d: dict):
        yaw_raw = d.get("sm_angular_vel")
        speed   = d.get("speed") or 0.0

        if not yaw_raw or len(yaw_raw) < 3 or speed < 60:
            return

        yaw = abs(yaw_raw[1])   # eixo Y = yaw rate

        if yaw >= self._th["oversteer_yaw"]:
            self._oversteer_count += 1
        else:
            if self._oversteer_count >= 3:
                if self._cooldown_ok("oversteer_recover", self._th["cooldown_improve"]):
                    self._on(self._say("oversteer_recover"))
            self._oversteer_count = 0
            return

        # Alerta só após 5 frames consecutivos (~250ms) para evitar falso positivo
        if self._oversteer_count == 5 and self._cooldown_ok("oversteer", self._th["cooldown_oversteer"]):
            self._prio(self._say("oversteer"))

    def _check_slip(self, d: dict):
        slip = d.get("sm_wheel_slip") or []
        if len(slip) < 4 or not any(s > 0.01 for s in slip):
            return

        if max(slip[2], slip[3]) >= self._th["slip_warn"]:
            if self._cooldown_ok("slip_rear", self._th["cooldown_slip"]):
                self._on(self._say("slip_rear"))

    def _check_improvements(self, d: dict):
        best = d.get("best_lap_ms") or 0
        last = d.get("last_lap_ms") or 0

        if best > 0 and last > 0 and last == best and self._prev_best_lap > 0:
            if last < self._prev_best_lap:
                delta_s = (self._prev_best_lap - last) / 1000.0
                if self._cooldown_ok("lap_improve", self._th["cooldown_improve"]):
                    self._on(self._say("lap_improve", delta=f"{delta_s:.2f}"))

        if best > 0:
            self._prev_best_lap = best

        sector_idx = d.get("sm_sector_index")
        last_sec   = d.get("sm_last_sector_ms") or 0

        if sector_idx is not None and last_sec > 0:
            prev = self._prev_best_sector.get(sector_idx, 0)
            if prev > 0 and last_sec < prev:
                delta_s = (prev - last_sec) / 1000.0
                if self._cooldown_ok(f"sector_{sector_idx}_improve", self._th["cooldown_improve"]):
                    self._on(self._say("sector_improve", num=sector_idx + 1, delta=f"{delta_s:.2f}"))
            if prev == 0 or last_sec < prev:
                self._prev_best_sector[sector_idx] = last_sec

    # ── Utilitário cooldown ──────────────────────────────────────────

    def _cooldown_ok(self, category: str, seconds: float) -> bool:
        """Retorna True e atualiza timestamp se o cooldown passou."""
        now  = time.monotonic()
        last = self._last.get(category, 0.0)
        if now - last >= seconds:
            self._last[category] = now
            return True
        return False
