import time
import socket
import json
import math

DEST     = ("127.0.0.1", 9001)
INTERVAL = 0.05   # 20Hz

# Tempos de setor simulados para uma pista de ~90s de volta
S1_TIME = 32000
S2_TIME = 30500
S3_TIME = 29000
LAP_TIME = S1_TIME + S2_TIME + S3_TIME   # 91500ms

def start_simulator():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print("[Mock] Iniciado — 20Hz, Ctrl+C para parar")

    tick          = 0
    spline        = 0.0
    lap           = 1
    lap_ms        = 0          # tempo corrente da volta em ms
    sector_index  = 0          # 0, 1 ou 2
    sector_times  = [0, 0, 0]  # setores da volta atual
    lap_history   = []         # [[s1,s2,s3], ...]
    best_lap      = 0
    fuel          = 50.0
    N_CARS        = 8

    try:
        while True:
            tick    += 1
            lap_ms  += int(INTERVAL * 1000)

            # ── Física simulada ─────────────────────────────────────────
            phase    = (tick % 200) / 200.0
            speed    = 80 + math.sin(phase * math.pi * 2) * 80
            rpm      = 3000 + math.sin(phase * math.pi * 2 + 0.5) * 4000
            gear     = max(1, min(6, int(speed / 50) + 1))
            throttle = max(0.0,  math.sin(phase * math.pi * 2))
            brake    = max(0.0, -math.sin(phase * math.pi * 2) * 0.6)
            clutch   = 0.0
            steer    = math.sin(tick * 0.05) * 45.0
            accel_g  = [steer / 90.0 * 2.5, 1.0, (throttle - brake) * 1.2]
            fuel     = max(0.0, fuel - 0.00005)

            tyre_temp_core = [
                75 + throttle * 15 + abs(steer) * 0.1,
                75 + throttle * 15 + abs(steer) * 0.1,
                70 + throttle * 10,
                70 + throttle * 10,
            ]
            tyre_psi = [27.2 + throttle * 0.8, 27.5 + throttle * 0.8,
                        26.8 + throttle * 0.5, 27.0 + throttle * 0.5]
            brake_temp = [200 + brake * 400, 200 + brake * 400,
                          150 + brake * 300, 150 + brake * 300]

            # ── Progressão de pista ──────────────────────────────────────
            prev_spline = spline
            spline = (spline + 0.0005) % 1.0

            # ── Setor atual (0-1: S1, 0.33-0.66: S2, 0.66-1.0: S3) ─────
            new_sector = 0 if spline < 0.333 else (1 if spline < 0.666 else 2)

            if new_sector != sector_index:
                # fim de setor: grava o tempo acumulado
                if sector_index == 0:
                    sector_times[0] = S1_TIME
                elif sector_index == 1:
                    sector_times[1] = S2_TIME

                # cruzou a linha (setor 2 → 0): nova volta
                if sector_index == 2 and new_sector == 0:
                    sector_times[2] = S3_TIME
                    lap_total = sum(sector_times)
                    if best_lap == 0 or lap_total < best_lap:
                        best_lap = lap_total
                    lap_history.insert(0, list(sector_times))
                    if len(lap_history) > 2:
                        lap_history.pop()
                    sector_times = [0, 0, 0]
                    lap    += 1
                    lap_ms  = 0

                sector_index = new_sector

            # ── Monta o pacote ───────────────────────────────────────────
            dados = {
                # bloco original
                "speed":          speed,
                "gear":           gear,
                "rpm":            rpm,
                "throttle":       throttle,
                "brake":          brake,
                "clutch":         clutch,
                "steer":          steer,
                "spline":         spline,
                "turbo":          0.0,
                "accel_g":        accel_g,
                "velocity":       [speed / 3.6, 0.0, 0.0],
                "tyre_temp_core": tyre_temp_core,
                "tyre_slip":      [0.02, 0.02, 0.01, 0.01],
                "suspension":     [0.01, 0.01, 0.01, 0.01],
                "last_lap_ms":    (S1_TIME + S2_TIME + S3_TIME) if lap > 1 else 0,
                "best_lap_ms":    best_lap,
                "lap_count":      lap,
                "position":       max(1, int(3 + math.sin(tick * 0.002) * 2)),
                "rt_position":    max(1, int(3 + math.sin(tick * 0.002) * 2)),
                "cars":           N_CARS,
                "gap_ahead_s":    round(abs(math.sin(tick * 0.04)) * 3.2, 1),
                "gap_behind_s":   round(abs(math.cos(tick * 0.035)) * 2.6, 1),

                # bloco shared memory (physics)
                "sm_fuel":             fuel,
                "sm_brake_temp":       brake_temp,
                "sm_tyre_pressure":    tyre_psi,
                "sm_tyre_temp_inner":  [t - 3 for t in tyre_temp_core],
                "sm_tyre_temp_middle": tyre_temp_core,
                "sm_tyre_temp_outer":  [t + 3 for t in tyre_temp_core],
                "sm_tyre_wear":        [0.02, 0.02, 0.01, 0.01],
                "sm_heading":          spline * 6.28,
                "sm_pitch":            0.0,
                "sm_roll":             steer / 90.0 * 0.05,
                "sm_air_temp":         22.0,
                "sm_road_temp":        34.0,
                "sm_brake_bias":       0.58,
                "sm_abs":              max(0.0, brake - 0.7),
                "sm_tc":               0.0,
                "sm_drs":              0.0,
                "sm_car_damage":       [0.0, 0.0, 0.0, 0.0, 0.0],

                # bloco shared memory (graphics)
                "sm_tyre_compound":      "SM",
                "sm_is_in_pit":          0,
                "sm_is_in_pit_lane":     0,
                "sm_session_time_left":  max(0.0, 1800.0 - tick * INTERVAL),
                "sm_distance_traveled":  spline * 4300.0,
                "sm_current_time_ms":    lap_ms,
                "sm_last_time_ms":       LAP_TIME if lap > 1 else 0,
                "sm_best_time_ms":       best_lap,
                "sm_sector_index":       sector_index,
                "sm_last_sector_ms":     sector_times[sector_index - 1] if sector_index > 0 else 0,

                # setores da volta atual
                "s1_ms": sector_times[0],
                "s2_ms": sector_times[1],
                "s3_ms": sector_times[2],

                # histórico de voltas
                "h1_s1": lap_history[0][0] if len(lap_history) > 0 else 0,
                "h1_s2": lap_history[0][1] if len(lap_history) > 0 else 0,
                "h1_s3": lap_history[0][2] if len(lap_history) > 0 else 0,
                "h2_s1": lap_history[1][0] if len(lap_history) > 1 else 0,
                "h2_s2": lap_history[1][1] if len(lap_history) > 1 else 0,
                "h2_s3": lap_history[1][2] if len(lap_history) > 1 else 0,

                "best_overall_ms": best_lap,
            }

            sock.sendto(json.dumps(dados).encode("utf-8"), DEST)
            time.sleep(INTERVAL)

    except KeyboardInterrupt:
        print("\n[Mock] Encerrado.")
    finally:
        sock.close()


if __name__ == "__main__":
    start_simulator()
