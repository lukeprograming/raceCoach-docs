import socket
import json

# --- Configuração ---
# Tem que ser o mesmo IP e porta que a app do AC está enviando
HOST = "127.0.0.1"
PORT = 9001

# Cria o socket UDP
# AF_INET = IPv4 | SOCK_DGRAM = UDP
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

# bind = "escuta nessa porta"
# O sender (AC) envia, o receiver faz bind para receber
sock.bind((HOST, PORT))

print(f"Aguardando dados na porta {PORT}...")
print("Abre o AC, entra numa sessão e ativa a app RaceCoach\n")

while True:
    # recvfrom bloqueia aqui até chegar um pacote
    # data  = os bytes que chegaram
    # addr  = (IP, porta) de quem enviou
    data, addr = sock.recvfrom(4096)

    # Converte os bytes de volta para dicionário Python
    telemetria = json.loads(data.decode("utf-8"))

    # Exibe os dados
    print(
        f"Speed: {telemetria['speed']:6.1f} km/h | "
        f"RPM: {telemetria['rpm']:6.0f} | "
        f"Gear: {telemetria['gear']} | "
        f"Throttle: {telemetria['throttle']:.2f} | "
        f"Brake: {telemetria['brake']:.2f}"
    )
