import socket
import json
import os
from datetime import datetime
import threading
from PySide6.QtCore import QObject, Signal
from overlay import Overlay
from PySide6.QtWidgets import QApplication
import sys

class raceCoach(QObject):
    dado_recebido = Signal(dict)

    def __init__(self, IP = "127.0.0.1", PORTA = 9001):
        super().__init__()
        self.IP = IP
        self.PORTA = PORTA
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((self.IP, self.PORTA))
        self.last_data = {}
        self.running = False

    def _listen(self):
        while self.running:
            dados, recebedor = self.sock.recvfrom(4096)
            dados_traduzidos = dados.decode("UTF-8")
            dicionario_dados = json.loads(dados_traduzidos)
            self.last_data = dicionario_dados
            self.dado_recebido.emit(self.last_data)

        
    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._listen, daemon=True)
        self.thread.start()        

if __name__ == "__main__":
    app = QApplication(sys.argv)
    rc = raceCoach()
    rc.start()
    overLay = Overlay()
    overLay.show()
    rc.dado_recebido.connect(overLay.updateRaceCoach)
    app.exec()
