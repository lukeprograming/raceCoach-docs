import sqlite3
import os
import shutil
from datetime import datetime

LOGS_DIR    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
FLUSH_EVERY = 20   # pacotes por commit (~1s a 20Hz)


class RaceLogger:
    """Grava telemetria em logs/{pista}/{carro}/{timestamp}.db"""

    def __init__(self):
        self._ts  = datetime.now().strftime("%Y%m%d_%H%M%S")
        pending   = os.path.join(LOGS_DIR, "_pending")
        os.makedirs(pending, exist_ok=True)
        self._path        = os.path.join(pending, "%s.db" % self._ts)
        self._conn        = sqlite3.connect(self._path)
        self._buf         = []
        self._tick        = 0
        self._session_set = False
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS session (
                started_at TEXT,
                car        TEXT DEFAULT '',
                track      TEXT DEFAULT ''
            );
            INSERT INTO session (started_at) VALUES (datetime('now','localtime'));

            CREATE TABLE IF NOT EXISTS telemetry (
                -- canais base
                lap       INTEGER,
                spline    REAL,
                time_ms   INTEGER,
                speed     REAL,
                rpm       REAL,
                gear      INTEGER,
                throttle  REAL,
                brake     REAL,
                clutch    REAL,
                steer     REAL,
                g_lat     REAL,
                g_long    REAL,
                lap_valid INTEGER DEFAULT 1,
                coord_x   REAL DEFAULT 0,
                coord_y   REAL DEFAULT 0,
                coord_z   REAL DEFAULT 0,

                -- transferência de peso / suspensão
                wl_fl     REAL DEFAULT 0,
                wl_fr     REAL DEFAULT 0,
                wl_rl     REAL DEFAULT 0,
                wl_rr     REAL DEFAULT 0,
                susp_fl   REAL DEFAULT 0,
                susp_fr   REAL DEFAULT 0,
                susp_rl   REAL DEFAULT 0,
                susp_rr   REAL DEFAULT 0,
                ride_f    REAL DEFAULT 0,
                ride_r    REAL DEFAULT 0,
                cg_h      REAL DEFAULT 0,

                -- dinâmica (yaw rate = detecção oversteer/understeer)
                yaw_rate  REAL DEFAULT 0,
                slip_fl   REAL DEFAULT 0,
                slip_fr   REAL DEFAULT 0,
                slip_rl   REAL DEFAULT 0,
                slip_rr   REAL DEFAULT 0,

                -- pressão dos pneus
                press_fl  REAL DEFAULT 0,
                press_fr  REAL DEFAULT 0,
                press_rl  REAL DEFAULT 0,
                press_rr  REAL DEFAULT 0,

                -- desgaste dos pneus
                wear_fl   REAL DEFAULT 0,
                wear_fr   REAL DEFAULT 0,
                wear_rl   REAL DEFAULT 0,
                wear_rr   REAL DEFAULT 0,

                -- temperatura interna dos pneus
                ti_fl     REAL DEFAULT 0,
                ti_fr     REAL DEFAULT 0,
                ti_rl     REAL DEFAULT 0,
                ti_rr     REAL DEFAULT 0,

                -- temperatura externa dos pneus
                to_fl     REAL DEFAULT 0,
                to_fr     REAL DEFAULT 0,
                to_rl     REAL DEFAULT 0,
                to_rr     REAL DEFAULT 0,

                -- sujeira nos pneus
                dirty_fl  REAL DEFAULT 0,
                dirty_fr  REAL DEFAULT 0,
                dirty_rl  REAL DEFAULT 0,
                dirty_rr  REAL DEFAULT 0,

                -- temperatura dos freios
                bkt_fl    REAL DEFAULT 0,
                bkt_fr    REAL DEFAULT 0,
                bkt_rl    REAL DEFAULT 0,
                bkt_rr    REAL DEFAULT 0,
                brake_bias REAL DEFAULT 0,

                -- motor / aero
                turbo     REAL DEFAULT 0,
                fuel      REAL DEFAULT 0,

                -- ambiente
                wind_spd  REAL DEFAULT 0,
                wind_dir  REAL DEFAULT 0,
                surf_grip REAL DEFAULT 0,
                air_temp  REAL DEFAULT 0,
                road_temp REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS ai_insights (
                lap        INTEGER,
                created_at TEXT,
                model      TEXT,
                insight    TEXT
            );
        """)
        self._conn.commit()

    def record(self, d: dict):
        if not self._session_set:
            car   = d.get("car")   or ""
            track = d.get("track") or ""
            if car or track:
                config     = d.get("track_config") or ""
                track_full = ("%s_%s" % (track, config)) if config else track
                self._conn.execute(
                    "UPDATE session SET car=?, track=?", (car, track_full)
                )
                self._conn.commit()
                self._flush()
                self._conn.close()
                new_dir  = os.path.join(LOGS_DIR, track_full, car)
                os.makedirs(new_dir, exist_ok=True)
                new_path = os.path.join(new_dir, "%s.db" % self._ts)
                shutil.move(self._path, new_path)
                self._path = new_path
                self._conn = sqlite3.connect(self._path)
                self._session_set = True

        g  = d.get("accel_g")              or [0.0, 0.0, 0.0]
        c  = d.get("car_coords")           or [0.0, 0.0, 0.0]
        wl = d.get("sm_wheel_load")        or [0.0, 0.0, 0.0, 0.0]
        su = d.get("sm_suspension_travel") or [0.0, 0.0, 0.0, 0.0]
        rh = d.get("sm_ride_height")       or [0.0, 0.0]
        sl = d.get("sm_wheel_slip")        or [0.0, 0.0, 0.0, 0.0]
        av = d.get("sm_angular_vel")       or [0.0, 0.0, 0.0]
        pr = d.get("sm_tyre_pressure")     or [0.0, 0.0, 0.0, 0.0]
        wr = d.get("sm_tyre_wear")         or [0.0, 0.0, 0.0, 0.0]
        ti = d.get("sm_tyre_temp_inner")   or [0.0, 0.0, 0.0, 0.0]
        to = d.get("sm_tyre_temp_outer")   or [0.0, 0.0, 0.0, 0.0]
        dy = d.get("sm_tyre_dirty")        or [0.0, 0.0, 0.0, 0.0]
        bt = d.get("sm_brake_temp")        or [0.0, 0.0, 0.0, 0.0]

        def _v(lst, i): return float(lst[i]) if lst and len(lst) > i else 0.0

        self._buf.append((
            # base (16 cols)
            d.get("lap_count")          or 0,
            d.get("spline")             or 0.0,
            d.get("sm_current_time_ms") or 0,
            d.get("speed")              or 0.0,
            d.get("rpm")                or 0.0,
            d.get("gear")               or 0,
            d.get("throttle")           or 0.0,
            d.get("brake")              or 0.0,
            d.get("clutch")             or 0.0,
            d.get("steer")              or 0.0,
            _v(g, 0), _v(g, 2),
            d.get("lap_valid", 1),
            _v(c, 0), _v(c, 1), _v(c, 2),
            # wheel load (4)
            _v(wl, 0), _v(wl, 1), _v(wl, 2), _v(wl, 3),
            # suspension (4)
            _v(su, 0), _v(su, 1), _v(su, 2), _v(su, 3),
            # ride height / CG (3)
            _v(rh, 0), _v(rh, 1),
            d.get("sm_cg_height")       or 0.0,
            # dynamics (5) — yaw_rate = angular_vel Y
            _v(av, 1),
            _v(sl, 0), _v(sl, 1), _v(sl, 2), _v(sl, 3),
            # tyre pressure (4)
            _v(pr, 0), _v(pr, 1), _v(pr, 2), _v(pr, 3),
            # tyre wear (4)
            _v(wr, 0), _v(wr, 1), _v(wr, 2), _v(wr, 3),
            # tyre temp inner (4)
            _v(ti, 0), _v(ti, 1), _v(ti, 2), _v(ti, 3),
            # tyre temp outer (4)
            _v(to, 0), _v(to, 1), _v(to, 2), _v(to, 3),
            # tyre dirty (4)
            _v(dy, 0), _v(dy, 1), _v(dy, 2), _v(dy, 3),
            # brakes (5)
            _v(bt, 0), _v(bt, 1), _v(bt, 2), _v(bt, 3),
            d.get("sm_brake_bias")      or 0.0,
            # engine / aero (2)
            d.get("sm_turbo_boost")     or 0.0,
            d.get("sm_fuel")            or 0.0,
            # environment (5)
            d.get("sm_wind_speed")      or 0.0,
            d.get("sm_wind_dir")        or 0.0,
            d.get("sm_surface_grip")    or 0.0,
            d.get("sm_air_temp")        or 0.0,
            d.get("sm_road_temp")       or 0.0,
        ))
        self._tick += 1
        if self._tick >= FLUSH_EVERY:
            self._flush()

    def _flush(self):
        if self._buf:
            self._conn.executemany(
                "INSERT INTO telemetry VALUES (" + ",".join(["?"] * 64) + ")",
                self._buf
            )
            self._conn.commit()
            self._buf.clear()
        self._tick = 0

    def close(self):
        self._flush()
        self._conn.close()

    @property
    def path(self) -> str:
        return self._path
