import socket
import json
import os
import sys
import signal
from datetime import datetime

IP   = "0.0.0.0"
PORT = 9001

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

ts_start    = datetime.now()
log_filename = f"captura_{ts_start.strftime('%Y%m%d_%H%M%S')}.txt"
log_path    = os.path.join(LOG_DIR, log_filename)

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((IP, PORT))
sock.settimeout(5.0)

def _handle_sigterm(signum, frame):
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, _handle_sigterm)

print("=" * 60)
print("  RACECOACH — DATA LOGGER")
print(f"  Escutando: {IP}:{PORT}")
print(f"  Log: {log_path}")
print("  Ctrl+C para encerrar e salvar resumo")
print("=" * 60 + "\n")

stats = {
    "packets":          0,
    "max_speed":        0.0,
    "max_rpm":          0.0,
    "max_throttle":     0.0,
    "max_brake":        0.0,
    "max_g_lat":        0.0,
    "max_g_lon":        0.0,
    "last_lap_ms":      0,
    "best_lap_ms":      0,
    "null_fields":      set(),
    "available_fields": set(),
}

LOG_EVERY = 20  # grava linha a cada 20 pacotes (~1s a 20Hz)


def fmt_lap(ms):
    if not ms or ms <= 0:
        return "--:--.---"
    m = int(ms) // 60000
    s = (int(ms) % 60000) / 1000.0
    return f"{m}:{s:06.3f}"


with open(log_path, "w", encoding="utf-8") as f:

    f.write("=" * 60 + "\n")
    f.write("  RACECOACH — SESSAO DE CAPTURA DE DADOS\n")
    f.write(f"  Inicio: {ts_start.strftime('%d/%m/%Y %H:%M:%S')}\n")
    f.write("=" * 60 + "\n\n")

    try:
        while True:
            try:
                raw, _ = sock.recvfrom(8192)
                if not raw:
                    continue
                try:
                    pkt = json.loads(raw.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
                stats["packets"] += 1

                # Rastreia quais campos chegam com valor vs None
                for k, v in pkt.items():
                    if v is None:
                        stats["null_fields"].add(k)
                    else:
                        stats["available_fields"].add(k)

                # --- Extrai valores com fallback seguro ---
                speed    = pkt.get("speed") or 0.0
                rpm      = pkt.get("rpm") or 0.0
                gear     = pkt.get("gear") or 0
                throttle = pkt.get("throttle") or 0.0
                brake    = pkt.get("brake") or 0.0
                spline   = pkt.get("spline") or 0.0
                fuel     = pkt.get("fuel")
                accel_g  = pkt.get("accel_g")
                tyre     = pkt.get("tyre_temp_core")
                lap      = pkt.get("lap_count") or 0
                last_lap = pkt.get("last_lap_ms")
                best_lap = pkt.get("best_lap_ms")

                # --- Atualiza estatísticas ---
                if speed    > stats["max_speed"]:    stats["max_speed"]    = speed
                if rpm      > stats["max_rpm"]:      stats["max_rpm"]      = rpm
                if throttle > stats["max_throttle"]: stats["max_throttle"] = throttle
                if brake    > stats["max_brake"]:    stats["max_brake"]    = brake
                if last_lap and last_lap > 0: stats["last_lap_ms"] = last_lap
                if best_lap and best_lap > 0: stats["best_lap_ms"] = best_lap

                if isinstance(accel_g, list) and len(accel_g) >= 3:
                    if abs(accel_g[0]) > stats["max_g_lat"]: stats["max_g_lat"] = abs(accel_g[0])
                    if abs(accel_g[2]) > stats["max_g_lon"]: stats["max_g_lon"] = abs(accel_g[2])

                # --- Primeiro pacote: dump completo para mapa de campos ---
                if stats["packets"] == 1:
                    f.write("=== MAPA DE CAMPOS (primeiro pacote) ===\n")
                    f.write(f"Total de campos recebidos: {len(pkt)}\n\n")
                    for key, val in pkt.items():
                        status = "OK  " if val is not None else "NULL"
                        f.write(f"  [{status}]  {key:25s}: {val}\n")
                    f.write("\n")
                    f.write("=" * 60 + "\n")
                    f.write("  LINHA DO TEMPO\n")
                    f.write("=" * 60 + "\n\n")
                    f.flush()

                    print("[+] Primeiro pacote recebido!")
                    print(f"    Campos com dados:  {sum(1 for v in pkt.values() if v is not None)}/{len(pkt)}")
                    print(f"    Campos nulos:      {sum(1 for v in pkt.values() if v is None)}/{len(pkt)}")
                    print()

                # --- Linha de log a cada ~1s ---
                if stats["packets"] % LOG_EVERY == 0:
                    t = datetime.now().strftime("%H:%M:%S")

                    f.write(f"[{t}] pkt#{stats['packets']:5d}  "
                            f"Speed:{speed:6.1f}km/h  "
                            f"G{gear}  "
                            f"RPM:{rpm:6.0f}  "
                            f"T:{throttle*100:5.1f}%  "
                            f"B:{brake*100:5.1f}%  "
                            f"Volta:{lap}  "
                            f"Pista:{spline*100:5.1f}%\n")

                    if isinstance(tyre, list) and len(tyre) == 4:
                        f.write(f"         Pneus °C  FL:{tyre[0]:5.1f}  FR:{tyre[1]:5.1f}  "
                                f"RL:{tyre[2]:5.1f}  RR:{tyre[3]:5.1f}\n")

                    if fuel is not None:
                        f.write(f"         Combustivel: {fuel:.2f} L\n")

                    if isinstance(accel_g, list) and len(accel_g) >= 3:
                        f.write(f"         G-Forces  Lat:{accel_g[0]:+.2f}  "
                                f"Vert:{accel_g[1]:+.2f}  "
                                f"Long:{accel_g[2]:+.2f}\n")

                    f.write("\n")
                    f.flush()

                # --- Display ao vivo no terminal ---
                tyre_str = ""
                if isinstance(tyre, list) and len(tyre) == 4:
                    tyre_str = (f"  Pneus:{tyre[0]:.0f}/"
                                f"{tyre[1]:.0f}/"
                                f"{tyre[2]:.0f}/"
                                f"{tyre[3]:.0f}°C")

                sys.stdout.write(
                    f"\r[{stats['packets']:5d}]  "
                    f"{speed:6.1f}km/h  G{gear}  "
                    f"{rpm:5.0f}rpm  "
                    f"T:{throttle*100:4.0f}%  B:{brake*100:4.0f}%  "
                    f"Volta:{lap}  Pista:{spline*100:4.1f}%"
                    f"{tyre_str}   "
                )
                sys.stdout.flush()

            except socket.timeout:
                sys.stdout.write("\r[Aguardando dados... Abra o jogo e entre em uma sessão]        ")
                sys.stdout.flush()

    except KeyboardInterrupt:
        print("\n\n[Logger] Encerrando e salvando resumo...")

    finally:
        ts_end    = datetime.now()
        dur_sec   = max(1, int((ts_end - ts_start).total_seconds()))

        f.write("\n" + "=" * 60 + "\n")
        f.write("  RESUMO DA SESSAO\n")
        f.write("=" * 60 + "\n\n")

        f.write(f"Duracao:                  {dur_sec // 60}m {dur_sec % 60}s\n")
        f.write(f"Total de pacotes:         {stats['packets']}\n")
        f.write(f"Taxa media:               {stats['packets'] / dur_sec:.1f} pkt/s\n\n")

        f.write("--- PERFORMANCE ---\n")
        f.write(f"Velocidade maxima:        {stats['max_speed']:.1f} km/h\n")
        f.write(f"RPM maximo:               {stats['max_rpm']:.0f}\n")
        f.write(f"Throttle maximo:          {stats['max_throttle']*100:.1f}%\n")
        f.write(f"Freio maximo:             {stats['max_brake']*100:.1f}%\n")
        f.write(f"G-Force lateral max:      {stats['max_g_lat']:.2f} G\n")
        f.write(f"G-Force longitudinal max: {stats['max_g_lon']:.2f} G\n\n")

        f.write("--- TEMPOS DE VOLTA ---\n")
        f.write(f"Ultima volta:             {fmt_lap(stats['last_lap_ms'])}\n")
        f.write(f"Melhor volta:             {fmt_lap(stats['best_lap_ms'])}\n\n")

        campos_ok   = sorted(stats["available_fields"])
        campos_null = sorted(stats["null_fields"] - stats["available_fields"])

        f.write("--- CAMPOS CONFIRMADOS COMO FUNCIONAIS ---\n")
        for c in campos_ok:
            f.write(f"  [OK]   {c}\n")

        f.write("\n--- CAMPOS QUE RETORNARAM NULL (nao disponivel ou nao suportado) ---\n")
        for c in campos_null:
            f.write(f"  [NULL] {c}\n")

        f.write(f"\nEncerrado em: {ts_end.strftime('%d/%m/%Y %H:%M:%S')}\n")
        f.write("=" * 60 + "\n")

        sock.close()
        print(f"[Logger] Log salvo em: {log_path}\n")
