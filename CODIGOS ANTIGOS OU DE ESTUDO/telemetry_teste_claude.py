import ctypes
import mmap
import tempfile
import os
from telemetryData import telemetryData, telemetryReader

def criar_memoria_falsa(dados: telemetryData) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix="_acpmf_physics")
    tmp.write(bytes(dados))
    tmp.close()
    return tmp.name

def test_leitura():
    # Dados simulados de uma volta qualquer
    dados_falsos = telemetryData(
        packetId   = 42,
        gas        = 0.85,
        brake      = 0.0,
        fuel       = 45.3,
        gear       = 4,
        rpms       = 6800,
        steerAngle = -0.12,
        speedKmh   = 178.5,
    )

    caminho = criar_memoria_falsa(dados_falsos)

    # Aponta o reader pro arquivo temporário
    reader = telemetryReader()
    reader.RECEBA_DOUTOR = caminho

    resultado = reader.leitor_de_telemetria()

    os.unlink(caminho)

    if resultado is None:
        print("FALHOU — leitor retornou None")
        return

    print("=== Dados lidos da memória ===")
    print(f"  packetId   : {resultado.packetId}")
    print(f"  gas        : {resultado.gas:.2f}")
    print(f"  brake      : {resultado.brake:.2f}")
    print(f"  fuel       : {resultado.fuel:.2f}")
    print(f"  gear       : {resultado.gear}")
    print(f"  rpms       : {resultado.rpms}")
    print(f"  steerAngle : {resultado.steerAngle:.4f}")
    print(f"  speedKmh   : {resultado.speedKmh:.2f}")

    # Checagem básica
    erros = []
    if resultado.packetId != dados_falsos.packetId:
        erros.append("packetId")
    if abs(resultado.gas - dados_falsos.gas) > 0.001:
        erros.append("gas")
    if abs(resultado.brake - dados_falsos.brake) > 0.001:
        erros.append("brake")
    if abs(resultado.fuel - dados_falsos.fuel) > 0.01:
        erros.append("fuel")
    if resultado.gear != dados_falsos.gear:
        erros.append("gear")
    if resultado.rpms != dados_falsos.rpms:
        erros.append("rpms")
    if abs(resultado.steerAngle - dados_falsos.steerAngle) > 0.0001:
        erros.append("steerAngle")
    if abs(resultado.speedKmh - dados_falsos.speedKmh) > 0.01:
        erros.append("speedKmh")

    print()
    if erros:
        print(f"FALHOU nos campos: {', '.join(erros)}")
    else:
        print("OK — todos os campos batem certinho")

if __name__ == "__main__":
    test_leitura()
