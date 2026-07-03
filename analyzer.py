"""
RaceCoach Analyzer — v0.6
FastAPI server que expõe os .db de sessão como API REST.
Frontend: analyzer_static/index.html (Plotly.js)

Estrutura de pastas:
  logs/{pista}/{carro}/{timestamp}.db   ← sessões novas (organizadas)
  logs/sessao_*.db                      ← sessões antigas (legado)
  logs/_pending/*.db                    ← sessões sem carro/pista ainda
"""
import asyncio
import csv
import io
import os
import re
import sqlite3
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from ai_coach import AICoach
from log_setup import get_logger

log = get_logger("Analyzer")

_ai_coach = AICoach()

LOGS_DIR   = Path(__file__).parent / "logs"
STATIC_DIR = Path(__file__).parent / "analyzer_static"

app = FastAPI(title="RaceCoach Analyzer", version="0.5")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ── Utilitários ─────────────────────────────────────────────────────

def _safe_name(s: str) -> bool:
    """Valida que o nome só tem caracteres seguros para caminhos."""
    return bool(re.fullmatch(r"[\w\-]+", s))

def _safe_ts(s: str) -> bool:
    return bool(re.fullmatch(r"\d{8}_\d{6}", s))

def _db_path(session: str) -> Path:
    """
    Aceita dois formatos:
      - novo:   "monza_full/ferrari_458_gt2/20260624_140608"
      - legado: "sessao_20260624_140608"
    """
    parts = session.split("/")
    if len(parts) == 3:
        track, car, ts = parts
        if not (_safe_name(track) and _safe_name(car) and _safe_ts(ts)):
            raise HTTPException(400, "Nome de sessão inválido")
        p = LOGS_DIR / track / car / f"{ts}.db"
    elif len(parts) == 1:
        if not re.fullmatch(r"sessao_\d{8}_\d{6}", session):
            raise HTTPException(400, "Nome de sessão inválido")
        p = LOGS_DIR / f"{session}.db"
    else:
        raise HTTPException(400, "Formato de sessão inválido")

    if not p.exists():
        raise HTTPException(404, "Sessão não encontrada")
    return p


def _conn(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _fmt_ms(ms: int) -> str:
    if ms <= 0:
        return "--:--.---"
    mins = ms // 60000
    secs = (ms % 60000) / 1000.0
    return f"{mins}:{secs:06.3f}"


def _session_info(p: Path, track: str = "", car: str = "") -> dict:
    """Lê metadados básicos de um .db e retorna dict de sessão."""
    try:
        with _conn(p) as con:
            row = con.execute(
                "SELECT started_at, car, track FROM session LIMIT 1"
            ).fetchone()
            n_laps = con.execute(
                "SELECT COUNT(DISTINCT lap) FROM telemetry WHERE lap > 0"
            ).fetchone()[0]
            n_rows = con.execute("SELECT COUNT(*) FROM telemetry").fetchone()[0]
    except Exception:
        return None

    t  = row["track"] if row else track
    c  = row["car"]   if row else car
    ts = p.stem  # "20260624_140608" ou "sessao_20260624_140608"

    # ID legível no formato track/car/ts ou sessao_...
    if track and car:
        session_id = f"{track}/{car}/{ts}"
    else:
        session_id = ts

    return {
        "id":         session_id,
        "ts":         ts,
        "started_at": row["started_at"] if row else "",
        "car":        c,
        "track":      t,
        "laps":       n_laps,
        "rows":       n_rows,
    }


# ── Rotas ───────────────────────────────────────────────────────────

@app.get("/")
def root():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/report")
def lap_report():
    """Página de relatório imprimível — ?session=...&lap=N"""
    return FileResponse(STATIC_DIR / "lap_report.html")


@app.get("/raw")
def raw_data_page():
    """Página de dump bruto de todos os dados — ?session=...&lap=N"""
    return FileResponse(STATIC_DIR / "raw_data.html")


@app.get("/api/raw")
def get_raw(session: str = Query(...), lap: int = Query(...)):
    """Retorna todas as colunas brutas de uma volta como JSON {columns, rows}."""
    path = _db_path(session)
    with sqlite3.connect(path) as con:
        cur = con.execute(
            "SELECT * FROM telemetry WHERE lap=? ORDER BY time_ms", (lap,)
        )
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()

    if not rows:
        raise HTTPException(404, f"Volta {lap} não encontrada")

    return {
        "session": session,
        "lap":     lap,
        "points":  len(rows),
        "columns": cols,
        "rows":    [list(r) for r in rows],
    }


@app.get("/api/export/csv")
def export_csv(session: str = Query(...), lap: int = Query(...)):
    """Download de todos os dados brutos de uma volta em formato CSV."""
    path = _db_path(session)

    def _generate():
        with sqlite3.connect(str(path)) as con:
            cur = con.execute(
                "SELECT * FROM telemetry WHERE lap=? ORDER BY time_ms", (lap,)
            )
            cols = [d[0] for d in cur.description]
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(cols)
            yield buf.getvalue()
            for row in cur:
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow([
                    round(v, 6) if isinstance(v, float) else v
                    for v in row
                ])
                yield buf.getvalue()

    parts   = session.split("/")
    track   = parts[0] if len(parts) == 3 else "sessao"
    car     = parts[1] if len(parts) == 3 else "desconhecido"
    fname   = f"racecoach_{track}_{car}_lap{lap}.csv"
    return StreamingResponse(
        _generate(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/tracks")
def list_tracks():
    """Lista as pistas disponíveis (pastas em logs/)."""
    if not LOGS_DIR.exists():
        return []
    tracks = []
    for d in sorted(LOGS_DIR.iterdir()):
        if d.is_dir() and not d.name.startswith("_") and _safe_name(d.name):
            tracks.append(d.name)
    return tracks


@app.get("/api/cars")
def list_cars(track: str = Query(...)):
    """Lista os carros disponíveis para uma pista."""
    if not _safe_name(track):
        raise HTTPException(400, "Nome de pista inválido")
    track_dir = LOGS_DIR / track
    if not track_dir.exists():
        raise HTTPException(404, "Pista não encontrada")
    cars = []
    for d in sorted(track_dir.iterdir()):
        if d.is_dir() and _safe_name(d.name):
            cars.append(d.name)
    return cars


@app.get("/api/sessions")
def list_sessions(
    track: Optional[str] = Query(None),
    car:   Optional[str] = Query(None),
):
    """
    Lista sessões disponíveis.
    Com filtros: retorna só sessões da pista/carro selecionados.
    Sem filtros: retorna todas (organizadas + legado).
    """
    sessions = []

    if LOGS_DIR.exists():
        # ── Sessões organizadas ─────────────────────────────────
        for track_dir in sorted(LOGS_DIR.iterdir(), reverse=True):
            if not track_dir.is_dir() or track_dir.name.startswith("_"):
                continue
            if not _safe_name(track_dir.name):
                continue
            if track and track_dir.name != track:
                continue
            for car_dir in sorted(track_dir.iterdir(), reverse=True):
                if not car_dir.is_dir() or not _safe_name(car_dir.name):
                    continue
                if car and car_dir.name != car:
                    continue
                for db_file in sorted(car_dir.glob("*.db"), reverse=True):
                    if not _safe_ts(db_file.stem):
                        continue
                    info = _session_info(db_file, track_dir.name, car_dir.name)
                    if info:
                        sessions.append(info)

        # ── Sessões legado (só sem filtro) ──────────────────────
        if not track and not car:
            for db_file in sorted(LOGS_DIR.glob("sessao_*.db"), reverse=True):
                info = _session_info(db_file)
                if info:
                    info["id"] = db_file.stem
                    sessions.append(info)

    return sessions


MIN_LAP_MS = 30_000  # descarта voltas < 30s (saídas de pit, fechamento de jogo, etc.)

@app.get("/api/laps")
def get_laps(session: str = Query(...)):
    path = _db_path(session)
    with _conn(path) as con:
        rows = con.execute("""
            SELECT lap,
                   MAX(time_ms) AS time_ms,
                   COUNT(*)     AS points
            FROM telemetry
            WHERE lap >= 0
            GROUP BY lap
            HAVING COUNT(*) > 80 AND MAX(time_ms) > :min_ms
            ORDER BY lap
        """, {"min_ms": MIN_LAP_MS}).fetchall()

    if not rows:
        return {"session": session, "laps": [], "best_ms": 0}

    times   = [r["time_ms"] for r in rows if r["lap"] > 0 and r["time_ms"] > 0]
    best_ms = min(times) if times else 0

    laps = []
    for r in rows:
        ms    = r["time_ms"]
        lap_n = r["lap"]
        is_out = lap_n == 0
        delta  = (ms - best_ms) if (best_ms > 0 and ms > 0 and not is_out) else None
        laps.append({
            "lap":       lap_n,
            "time_ms":   ms,
            "time_str":  _fmt_ms(ms),
            "delta_ms":  delta,
            "delta_str": (f"+{delta/1000:.3f}" if delta and delta > 0
                          else f"{delta/1000:.3f}" if delta else ""),
            "is_best":   (ms == best_ms and not is_out),
            "is_out":    is_out,
            "is_valid":  True,
            "points":    r["points"],
        })

    return {"session": session, "laps": laps, "best_ms": best_ms}


@app.get("/api/channels")
def get_channels(session: str = Query(...), lap: int = Query(...)):
    path = _db_path(session)
    with _conn(path) as con:
        rows = con.execute("""
            SELECT spline, time_ms, speed, rpm, gear,
                   throttle, brake, clutch, steer, g_lat, g_long
            FROM telemetry
            WHERE lap = ?
            ORDER BY spline
        """, (lap,)).fetchall()

    if not rows:
        raise HTTPException(404, f"Volta {lap} não encontrada")

    cols = [dict(r) for r in rows]
    return {
        "lap":      lap,
        "points":   len(cols),
        "spline":   [r["spline"]              for r in cols],
        "time_ms":  [r["time_ms"]             for r in cols],
        "speed":    [round(r["speed"],    1)   for r in cols],
        "rpm":      [round(r["rpm"],      0)   for r in cols],
        "gear":     [r["gear"]                for r in cols],
        "throttle": [round(r["throttle"] * 100, 1) for r in cols],
        "brake":    [round(r["brake"]    * 100, 1) for r in cols],
        "steer":    [round(r["steer"],    2)   for r in cols],
        "g_lat":    [round(r["g_lat"],    3)   for r in cols],
        "g_long":   [round(r["g_long"],   3)   for r in cols],
    }


@app.get("/api/track_map")
def get_track_map(session: str = Query(...), lap: int = Query(...)):
    path = _db_path(session)
    with _conn(path) as con:
        cols = [r[1] for r in con.execute("PRAGMA table_info(telemetry)").fetchall()]
        if "coord_x" not in cols:
            raise HTTPException(404, "Sessão não possui dados de coordenadas (grave uma nova sessão)")

        rows = con.execute("""
            SELECT spline, speed, coord_x, coord_y, coord_z
            FROM telemetry
            WHERE lap = ?
            ORDER BY spline
        """, (lap,)).fetchall()

    if not rows:
        raise HTTPException(404, f"Volta {lap} não encontrada")

    return {
        "lap":    lap,
        "points": len(rows),
        "spline": [r["spline"]           for r in rows],
        "speed":  [round(r["speed"], 1)  for r in rows],
        "x":      [round(r["coord_x"], 2) for r in rows],
        "y":      [round(r["coord_y"], 2) for r in rows],
        "z":      [round(r["coord_z"], 2) for r in rows],
    }


@app.get("/api/compare")
def compare_laps(
    session: str = Query(...),
    ref:     int  = Query(...),
    comp:    int  = Query(...),
):
    path = _db_path(session)
    with _conn(path) as con:
        def _fetch(lap_n):
            rows = con.execute("""
                SELECT spline, time_ms, speed, throttle, brake, rpm, g_lat, steer
                FROM telemetry
                WHERE lap = ?
                  AND NOT (spline < 0.05 AND time_ms > 30000)
                ORDER BY time_ms
            """, (lap_n,)).fetchall()
            return [dict(r) for r in rows]

        ref_rows  = _fetch(ref)
        comp_rows = _fetch(comp)

    if not ref_rows or not comp_rows:
        raise HTTPException(404, "Uma das voltas não foi encontrada")

    def _arrays(rows):
        sp    = np.array([r["spline"]   for r in rows])
        t     = np.array([r["time_ms"]  for r in rows], dtype=float)
        spd   = np.array([r["speed"]    for r in rows])
        thr   = np.array([r["throttle"] for r in rows]) * 100
        brk   = np.array([r["brake"]    for r in rows]) * 100
        rpm   = np.array([r["rpm"]      for r in rows])
        gl    = np.array([r["g_lat"]    for r in rows])
        steer = np.array([r["steer"]    for r in rows])
        return sp, t, spd, thr, brk, rpm, gl, steer

    r_sp, r_t, r_spd, r_thr, r_brk, r_rpm, r_gl, r_steer = _arrays(ref_rows)
    c_sp, c_t, c_spd, c_thr, c_brk, c_rpm, c_gl, c_steer = _arrays(comp_rows)

    grid = np.linspace(
        max(r_sp.min(), c_sp.min()),
        min(r_sp.max(), c_sp.max()),
        800
    )

    def _i(sp, arr): return np.interp(grid, sp, arr)

    delta  = (_i(c_sp, c_t) - _i(r_sp, r_t)) / 1000.0

    def _lst(a): return [round(float(x), 3) for x in a]

    return {
        "grid":        _lst(grid),
        "delta_s":     _lst(delta),
        "ref_speed":   _lst(_i(r_sp, r_spd)),
        "comp_speed":  _lst(_i(c_sp, c_spd)),
        "ref_thr":     _lst(_i(r_sp, r_thr)),
        "comp_thr":    _lst(_i(c_sp, c_thr)),
        "ref_brk":     _lst(_i(r_sp, r_brk)),
        "comp_brk":    _lst(_i(c_sp, c_brk)),
        "ref_steer":   _lst(_i(r_sp, r_steer)),
        "comp_steer":  _lst(_i(c_sp, c_steer)),
        "ref_lap":     ref,
        "comp_lap":    comp,
    }


# ── Física / canais expandidos ───────────────────────────────────────

_PHYS_COLS = {
    "wl_fl", "wl_fr", "wl_rl", "wl_rr",
    "susp_fl", "susp_fr", "susp_rl", "susp_rr",
    "ride_f", "ride_r", "cg_h",
    "yaw_rate",
    "slip_fl", "slip_fr", "slip_rl", "slip_rr",
    "press_fl", "press_fr", "press_rl", "press_rr",
    "wear_fl", "wear_fr", "wear_rl", "wear_rr",
    "ti_fl", "ti_fr", "ti_rl", "ti_rr",
    "to_fl", "to_fr", "to_rl", "to_rr",
    "dirty_fl", "dirty_fr", "dirty_rl", "dirty_rr",
    "bkt_fl", "bkt_fr", "bkt_rl", "bkt_rr",
    "brake_bias", "turbo", "fuel",
    "wind_spd", "wind_dir", "surf_grip", "air_temp", "road_temp",
}


@app.get("/api/physics")
def get_physics(session: str = Query(...), lap: int = Query(...)):
    """
    Retorna canais de física por ponto de spline para a volta indicada.
    Somente sessões gravadas com race_logger v0.6+ possuem esses dados.
    """
    path = _db_path(session)
    with _conn(path) as con:
        existing = {r[1] for r in con.execute("PRAGMA table_info(telemetry)").fetchall()}
        available = sorted(_PHYS_COLS & existing)

        if not available:
            raise HTTPException(
                404,
                "Esta sessão não possui dados de física expandidos. "
                "Grave uma nova sessão com o RaceCoach atualizado."
            )

        sel = ", ".join(["spline"] + available)
        rows = con.execute(
            f"SELECT {sel} FROM telemetry WHERE lap=? ORDER BY spline",
            (lap,)
        ).fetchall()

    if not rows:
        raise HTTPException(404, f"Volta {lap} não encontrada")

    result: dict = {
        "lap": lap,
        "points": len(rows),
        "spline": [r[0] for r in rows],
        "available_channels": available,
    }
    for i, col in enumerate(available, start=1):
        result[col] = [round(r[i], 4) if r[i] is not None else 0.0 for r in rows]

    return result


# ── AI Coach endpoints ───────────────────────────────────────────────

@app.get("/api/ai/status")
def ai_status():
    """Retorna status do AI Coach (container Docker + modelo)."""
    return _ai_coach.status()


@app.get("/api/ai/insights")
def ai_insights(session: str = Query(...), lap: Optional[int] = Query(None)):
    """
    Retorna insights já salvos no DB.
    Se lap for omitido, retorna todos os insights da sessão.
    """
    path = _db_path(session)
    with _conn(path) as con:
        # Verifica se a tabela existe
        tables = {r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()}
        if "ai_insights" not in tables:
            return []

        if lap is not None:
            rows = con.execute(
                "SELECT lap, created_at, model, insight FROM ai_insights WHERE lap=? ORDER BY created_at DESC",
                (lap,)
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT lap, created_at, model, insight FROM ai_insights ORDER BY lap, created_at DESC"
            ).fetchall()

    return [
        {"lap": r[0], "created_at": r[1], "model": r[2], "insight": r[3]}
        for r in rows
    ]


@app.post("/api/ai/analyze")
async def ai_analyze(session: str = Query(...), lap: int = Query(...)):
    """
    Dispara análise de IA para a volta indicada.
    Pode levar 5-20 segundos (chamada síncrona ao Ollama).
    """
    if not _ai_coach.ready:
        raise HTTPException(
            503,
            "AI Coach não está pronto. Certifique-se de que o RaceCoach Launcher "
            "está aberto para inicializar o container Ollama."
        )
    path = _db_path(session)
    result = await asyncio.to_thread(_ai_coach.analyze_now, str(path), lap)
    if "error" in result:
        raise HTTPException(500, result["error"])
    return result


# ── Entry point ─────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    log.info("RaceCoach Analyzer → http://localhost:8765")
    uvicorn.run(app, host="0.0.0.0", port=8765, log_config=None)
