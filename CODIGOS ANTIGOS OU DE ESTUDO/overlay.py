import sys
import socket
import json
import threading

from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel
from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtGui import QFont


# --- Sinal para comunicação entre threads ---
# A thread UDP não pode atualizar a UI diretamente (só a thread principal pode)
# Usamos Signal para avisar a thread principal de forma segura
class Receiver(QObject):
    dados_recebidos = Signal(dict)

    def iniciar(self):
        # Roda em thread de fundo — não bloqueia a UI
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 9001))
        while True:
            data, _ = sock.recvfrom(4096)
            telemetria = json.loads(data.decode("utf-8"))
            self.dados_recebidos.emit(telemetria)


# --- Overlay ---
class Overlay(QWidget):
    def __init__(self):
        super().__init__()

        # Janela sem borda, sempre no topo, sem aparecer na taskbar
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )

        # Tamanho e posição: canto superior esquerdo
        self.setGeometry(10, 10, 160, 110)

        # Fundo preto
        self.setStyleSheet("background-color: black;")

        # Layout com os labels
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        font = QFont("Monospace", 11)
        font.setBold(True)

        self.label_speed = QLabel("Speed: ---")
        self.label_rpm   = QLabel("RPM:   ---")
        self.label_gear  = QLabel("Gear:  ---")

        for label in [self.label_speed, self.label_rpm, self.label_gear]:
            label.setFont(font)
            label.setStyleSheet("color: white;")
            layout.addWidget(label)

    def atualizar(self, dados):
        self.label_speed.setText(f"Speed: {dados['speed']:.0f} km/h")
        self.label_rpm.setText(  f"RPM:   {dados['rpm']:.0f}")
        self.label_gear.setText( f"Gear:  {dados['gear']}")


if __name__ == "__main__":
    app = QApplication(sys.argv)

    overlay = Overlay()
    overlay.show()

    # Cria o receiver e conecta o sinal ao método de atualização da UI
    receiver = Receiver()
    receiver.dados_recebidos.connect(overlay.atualizar)

    # Roda o receiver em thread de fundo
    thread = threading.Thread(target=receiver.iniciar, daemon=True)
    thread.start()

    sys.exit(app.exec())
