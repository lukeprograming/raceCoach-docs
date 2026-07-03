import sys
import os
import re
import signal
import socket
import json
import subprocess
import threading
import time
import psutil
from datetime import datetime

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from PySide6.QtCore import Qt, QObject, Signal, QTimer
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout,
    QLabel, QPushButton, QFrame, QCheckBox,
    QSystemTrayIcon, QMenu, QStyle
)

from overlay import HUD
from race_logger import RaceLogger
from ai_coach import AICoach
from voice_output import VoiceOutput
from realtime_monitor import RealtimeMonitor
from log_setup import get_logger

log = get_logger("Launcher")

AC_PROCESSES    = ("acs.exe", "assettocorsa.exe")
RECORDINGS_DIR  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recordings")


def _safe_filename(s: str) -> str:
    return re.sub(r'[^a-zA-Z0-9_\-]', '_', s).strip('_') or "unknown"



class LapRecorder:
    """Grava a tela por volta via ffmpeg x11grab (captura XWayland :0).

    Fluxo: start() → grava em _gravando.mp4 → stop() → renomeia para
    {HH-MM-SS}_{car}_{track}.mp4 na pasta recordings/{YYYY-MM-DD}/.
    """

    def __init__(self):
        self._proc   = None
        self._folder = ""
        self._tmp    = ""
        self._car    = "unknown"
        self._track  = "unknown"

    def update_meta(self, car: str, track: str):
        if car:   self._car   = _safe_filename(car)
        if track: self._track = _safe_filename(track)

    def start(self):
        self.stop()
        date_str     = datetime.now().strftime("%Y-%m-%d")
        self._folder = os.path.join(RECORDINGS_DIR, date_str)
        os.makedirs(self._folder, exist_ok=True)
        self._tmp    = os.path.join(self._folder, "_gravando.mp4")
        if os.path.exists(self._tmp):
            os.remove(self._tmp)
        cmd = [
            "gpu-screen-recorder",
            "-w", "HDMI-A-3",
            "-c", "mp4",
            "-f", "30",
            "-k", "h264",
            "-a", "default_output",
            "-o", self._tmp,
        ]
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self):
        if not self._proc:
            return
        if self._proc.poll() is None:
            self._proc.send_signal(signal.SIGINT)
            try:
                self._proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        if self._tmp and os.path.exists(self._tmp):
            ts    = datetime.now().strftime("%H-%M-%S")
            final = os.path.join(self._folder, f"{ts}_{self._car}_{self._track}.mp4")
            os.rename(self._tmp, final)
        self._tmp = ""
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")
_DEFAULTS     = {
    "gmeter": True, "slip": True, "trace": True, "tyres": True,
    "sectors": False, "position": True, "mode": "full",
    "voice_enabled": True, "voice_lang": "pt-BR", "ai_realtime_enabled": True,
}

def _load_settings() -> dict:
    try:
        with open(SETTINGS_FILE) as f:
            data = json.load(f)
        return {**_DEFAULTS, **data}
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(_DEFAULTS)

def _save_settings(cfg: dict):
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass

STEAM_BIN  = "/usr/bin/steam"
AC_GAME_ID = "steam://rungameid/244210"

def ac_is_running() -> bool:
    for proc in psutil.process_iter(["cmdline"]):
        try:
            cmdline = " ".join(proc.info["cmdline"] or []).lower()
            if any(p in cmdline for p in AC_PROCESSES):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return False


STYLE = """
QWidget#launcher {
    background-color: #0f1117;
    border: 1px solid #1e293b;
    border-radius: 8px;
}
QWidget#cfg_panel {
    background-color: #0a0d14;
    border: 1px solid #1e293b;
    border-radius: 6px;
}
QPushButton#icon_btn {
    background-color: rgba(20, 24, 33, 220);
    color: #64748b;
    border: 1px solid #1e293b;
    border-radius: 6px;
    font-size: 16px;
    padding: 0;
}
QPushButton#icon_btn:hover    { background-color: #1e293b; color: #f8fafc; border-color: #334155; }
QPushButton#icon_btn:disabled { color: #1e293b; border-color: #0f172a; }
QPushButton#icon_btn:checked  { color: #f59e0b; border-color: #854d0e; background-color: #1c1407; }

QPushButton#icon_danger {
    background-color: rgba(20, 24, 33, 220);
    color: #334155;
    border: 1px solid #1e293b;
    border-radius: 6px;
    font-size: 16px;
    padding: 0;
}
QPushButton#icon_danger:hover { color: #ef4444; border-color: #7f1d1d; }

QCheckBox {
    color: #94a3b8;
    font-size: 10px;
    font-family: 'JetBrains Mono', monospace;
    spacing: 6px;
}
QCheckBox::indicator {
    width: 12px; height: 12px;
    border: 1px solid #334155;
    border-radius: 3px;
    background-color: #0f172a;
}
QCheckBox::indicator:checked { background-color: #1d4ed8; border-color: #1d4ed8; }
QLabel { color: #94a3b8; font-family: 'JetBrains Mono', monospace; font-size: 10px; }
"""

STATUS_COLORS = {
    "idle":    "#475569",
    "running": "#f59e0b",
    "live":    "#22c55e",
    "error":   "#ef4444",
}

_BTN = 32   # tamanho do botão ícone (px)


class UDPReceiver(QObject):
    data_received  = Signal(dict)
    status_changed = Signal(str, str)

    def __init__(self, ip="0.0.0.0", port=9001):
        super().__init__()
        self.ip, self.port = ip, port
        self._running = False
        self._sock    = None

    def start(self):
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._running = False
        try: self._sock and self._sock.close()
        except: pass

    def _loop(self):
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.bind((self.ip, self.port))
            self._sock.settimeout(2.0)
        except Exception as e:
            self.status_changed.emit(f"Erro UDP: {e}", "error")
            return

        last_pkt      = 0
        session_alive = False

        while self._running:
            try:
                raw, _ = self._sock.recvfrom(8192)
                if not raw: continue
                try:
                    d = json.loads(raw.decode("utf-8"))
                except: continue

                last_pkt = time.time()
                if not session_alive:
                    session_alive = True
                    self.status_changed.emit("Sessão ativa — HUD aberto", "live")

                self.data_received.emit(d)

            except socket.timeout:
                if session_alive and time.time() - last_pkt > 6:
                    session_alive = False
                    self.status_changed.emit("Sessão encerrada", "running")


class SettingsPanel(QWidget):
    """Painel de configurações flutuante — abre à esquerda do launcher."""
    changed = Signal(dict)

    def __init__(self, settings: dict):
        super().__init__(None,
                         Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setObjectName("cfg_panel")
        self.setFixedWidth(192)
        self.setStyleSheet(STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(5)

        hdr = QLabel("CONFIGURAÇÕES")
        hdr.setStyleSheet(
            "font-size: 8px; color: #475569; letter-spacing: 2px; font-family: monospace;")
        layout.addWidget(hdr)

        # ── Modo ──────────────────────────────────────────────────────
        lbl_modo = QLabel("MODO")
        lbl_modo.setStyleSheet(
            "font-size: 8px; color: #334155; font-family: monospace; margin-top: 4px;")
        layout.addWidget(lbl_modo)

        self._cb_compact = QCheckBox("Compacto  (~480px)")
        self._cb_compact.setChecked(settings.get("mode") == "compact")
        layout.addWidget(self._cb_compact)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #1e293b; margin: 2px 0;")
        layout.addWidget(sep)

        # ── Visibilidade ──────────────────────────────────────────────
        lbl_vis = QLabel("VISIBILIDADE")
        lbl_vis.setStyleSheet(
            "font-size: 8px; color: #334155; font-family: monospace;")
        layout.addWidget(lbl_vis)

        self._cb_gmeter  = QCheckBox("G-meter")
        self._cb_tyres   = QCheckBox("Módulo de pneus")
        self._cb_sectors = QCheckBox("Grade de setores")

        for cb, key in [
            (self._cb_gmeter,  "gmeter"),
            (self._cb_tyres,   "tyres"),
            (self._cb_sectors, "sectors"),
        ]:
            cb.setChecked(settings.get(key, True))
            layout.addWidget(cb)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.HLine)
        sep2.setStyleSheet("color: #1e293b; margin: 2px 0;")
        layout.addWidget(sep2)

        # ── Novas features ────────────────────────────────────────────
        lbl_new = QLabel("ANÁLISE")
        lbl_new.setStyleSheet(
            "font-size: 8px; color: #334155; font-family: monospace;")
        layout.addWidget(lbl_new)

        self._cb_slip  = QCheckBox("Indicador U/O  (sob G-meter)")
        self._cb_trace = QCheckBox("Trace pedais  (5 segundos)")

        for cb, key in [
            (self._cb_slip,  "slip"),
            (self._cb_trace, "trace"),
        ]:
            cb.setChecked(settings.get(key, True))
            layout.addWidget(cb)

        sep3 = QFrame()
        sep3.setFrameShape(QFrame.HLine)
        sep3.setStyleSheet("color: #1e293b; margin: 2px 0;")
        layout.addWidget(sep3)

        # ── Voz / AI ──────────────────────────────────────────────────
        lbl_voice = QLabel("VOZ / AI")
        lbl_voice.setStyleSheet(
            "font-size: 8px; color: #334155; font-family: monospace;")
        layout.addWidget(lbl_voice)

        self._cb_voice_on    = QCheckBox("Voz ativada")
        self._cb_voice_en    = QCheckBox("Inglês  (Amy)   [desmarcado = Faber]")
        self._cb_ai_realtime = QCheckBox("AI em tempo real")

        self._cb_voice_on.setChecked(settings.get("voice_enabled", True))
        self._cb_voice_en.setChecked(settings.get("voice_lang", "pt-BR") == "en-US")
        self._cb_ai_realtime.setChecked(settings.get("ai_realtime_enabled", True))

        layout.addWidget(self._cb_voice_on)
        layout.addWidget(self._cb_voice_en)
        layout.addWidget(self._cb_ai_realtime)

        for cb in [self._cb_compact, self._cb_gmeter, self._cb_tyres,
                   self._cb_sectors, self._cb_slip, self._cb_trace,
                   self._cb_voice_on, self._cb_voice_en, self._cb_ai_realtime]:
            cb.stateChanged.connect(self._emit)

    def _emit(self):
        self.changed.emit(self._build())

    def _build(self) -> dict:
        return {
            "mode":                "compact" if self._cb_compact.isChecked() else "full",
            "gmeter":              self._cb_gmeter.isChecked(),
            "tyres":               self._cb_tyres.isChecked(),
            "sectors":             self._cb_sectors.isChecked(),
            "slip":                self._cb_slip.isChecked(),
            "trace":               self._cb_trace.isChecked(),
            "position":            True,
            "voice_enabled":       self._cb_voice_on.isChecked(),
            "voice_lang":          "en-US" if self._cb_voice_en.isChecked() else "pt-BR",
            "ai_realtime_enabled": self._cb_ai_realtime.isChecked(),
        }


class Launcher(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RaceCoach")
        self.setFixedWidth(40)
        # Usamos Qt.Window | Qt.Tool de forma explícita para remover da Taskbar e do Alt+Tab no KDE
        self.setWindowFlags(Qt.Window | Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setObjectName("launcher")
        self.setStyleSheet(STYLE)

        self._hud            = None
        self._drag_pos       = None
        self._moving_hud     = False
        self._ac_was_running = False
        self._ac_gone_count  = 0
        self._settings       = _load_settings()
        self._logger         = None
        self._lap_recorder   = LapRecorder()
        self._last_lap       = -1
        self._ai_coach       = AICoach()
        self._voice          = VoiceOutput(self._settings)
        self._monitor        = RealtimeMonitor(
            self._settings,
            on_message  = self._voice.speak,
            on_priority = lambda t: self._voice.speak(t, priority=True),
        )

        # Inicia container Ollama em background para não travar a UI
        threading.Thread(
            target=self._ai_coach.start_container,
            daemon=True, name="ai-coach-init"
        ).start()

        # ── System Tray Icon ────────────────────────────────────────
        self.tray_icon = QSystemTrayIcon(self)
        
        # Configurar o ícone de bandeja (procurar por arquivos ou usar padrão do sistema)
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png")
        if os.path.exists(icon_path):
            tray_icon_img = QIcon(icon_path)
        else:
            # Fallback elegante usando ícones de tema ou padrão Qt
            tray_icon_img = QIcon.fromTheme("applications-games")
            if tray_icon_img.isNull():
                tray_icon_img = QIcon.fromTheme("preferences-system")
            if tray_icon_img.isNull():
                tray_icon_img = self.style().standardIcon(QStyle.SP_ComputerIcon)
        
        self.tray_icon.setIcon(tray_icon_img)

        # Criar o menu de contexto da bandeja
        tray_menu = QMenu(self)
        
        restore_action = QAction("Abrir Launcher", self)
        restore_action.triggered.connect(self.show_launcher)
        
        exit_action = QAction("Fechar RaceCoach", self)
        exit_action.triggered.connect(self._quit)
        
        tray_menu.addAction(restore_action)
        tray_menu.addSeparator()
        tray_menu.addAction(exit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

        # Capturar o clique direto no ícone da bandeja (Single Click)
        self.tray_icon.activated.connect(self.on_tray_icon_activated)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(5)

        # ── Status dot ──────────────────────────────────────────────
        self.status_dot = QLabel("●")
        self.status_dot.setAlignment(Qt.AlignCenter)
        self._set_status("Pronto para iniciar", "idle")
        layout.addWidget(self.status_dot)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #1e293b;")
        layout.addWidget(sep)

        # ── Botões ─────────────────────────────────────────────────
        self.btn_ac = self._mk_btn("▶", "Iniciar Assetto Corsa")
        self.btn_ac.clicked.connect(self._launch_ac)
        layout.addWidget(self.btn_ac, alignment=Qt.AlignCenter)

        self.btn_move = self._mk_btn("⊹", "Mover / Redimensionar HUD", checkable=True)
        self.btn_move.setEnabled(False)
        self.btn_move.clicked.connect(self._toggle_hud_edit)
        layout.addWidget(self.btn_move, alignment=Qt.AlignCenter)

        self.btn_analyzer = self._mk_btn("⊞", "Abrir analisador de telemetria")
        self.btn_analyzer.clicked.connect(self._open_analyzer)
        layout.addWidget(self.btn_analyzer, alignment=Qt.AlignCenter)

        self.btn_cfg = self._mk_btn("⚙", "Configurações", checkable=True)
        self.btn_cfg.clicked.connect(self._toggle_settings_panel)
        layout.addWidget(self.btn_cfg, alignment=Qt.AlignCenter)

        layout.addStretch()

        btn_quit = QPushButton("✕")
        btn_quit.setObjectName("icon_danger")
        btn_quit.setFixedSize(_BTN, _BTN)
        btn_quit.setToolTip("Ocultar para a bandeja")
        btn_quit.clicked.connect(self.close)
        layout.addWidget(btn_quit, alignment=Qt.AlignCenter)

        # ── Painel de settings (janela flutuante) ───────────────────
        self._cfg_panel = SettingsPanel(self._settings)
        self._cfg_panel.changed.connect(self._on_settings_changed)

        # ── UDP + timers ────────────────────────────────────────────
        self._receiver = UDPReceiver()
        self._receiver.data_received.connect(self._on_data)
        self._receiver.status_changed.connect(self._on_status)
        self._receiver.start()

        self._proc_timer = QTimer(self)
        self._proc_timer.timeout.connect(self._check_ac_process)
        self._proc_timer.start(3000)

        if not ac_is_running():
            QTimer.singleShot(500, self._launch_ac)

        screen = QApplication.primaryScreen().geometry()
        self.move(screen.width() - self.width() - 10,
                  screen.height() - self.height() - 60)

    # ── Helpers ─────────────────────────────────────────────────────

    def _mk_btn(self, icon: str, tooltip: str, checkable: bool = False) -> QPushButton:
        btn = QPushButton(icon)
        btn.setObjectName("icon_btn")
        btn.setFixedSize(_BTN, _BTN)
        btn.setToolTip(tooltip)
        btn.setCheckable(checkable)
        return btn

    def _set_status(self, text: str, state: str):
        color = STATUS_COLORS.get(state, "#475569")
        self.status_dot.setStyleSheet(
            f"font-size: 12px; color: {color}; font-family: monospace;")
        self.status_dot.setToolTip(text)

    # ── Ações ───────────────────────────────────────────────────────

    def _launch_ac(self):
        try:
            subprocess.Popen([STEAM_BIN, AC_GAME_ID],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.btn_ac.setEnabled(False)
            self._set_status("Content Manager abrindo…", "running")
            log.info("Assetto Corsa iniciado via Steam.")
        except Exception as e:
            self._set_status(f"Erro: {e}", "error")
            log.error("Falha ao iniciar AC: %s", e)

    def _open_analyzer(self):
        import socket as _sock
        # verifica se o servidor já está rodando
        try:
            _sock.create_connection(("127.0.0.1", 8765), timeout=0.5).close()
        except OSError:
            # não está rodando — sobe em background
            analyzer_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "analyzer.py"
            )
            subprocess.Popen(
                [sys.executable, analyzer_path],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        # abre o browser após 800ms (tempo para o server subir)
        QTimer.singleShot(800, lambda: subprocess.Popen(
            ["xdg-open", "http://localhost:8765"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ))

    def _toggle_settings_panel(self):
        if self._cfg_panel.isVisible():
            self._cfg_panel.hide()
            self.btn_cfg.setChecked(False)
        else:
            geo = self.geometry()
            self._cfg_panel.adjustSize()
            self._cfg_panel.move(geo.x() - self._cfg_panel.width() - 4, geo.y())
            self._cfg_panel.show()
            self.btn_cfg.setChecked(True)

    def _on_settings_changed(self, cfg: dict):
        old_lang    = self._settings.get("voice_lang", "pt-BR")
        old_enabled = self._settings.get("voice_enabled", True)

        # Merge preserva chaves não gerenciadas pelo painel (ex: voice_thresholds)
        self._settings = {**self._settings, **cfg}
        _save_settings(self._settings)

        if self._hud:
            self._hud.apply_settings(self._settings)

        # Recria VoiceOutput se idioma ou ativação mudou
        if cfg.get("voice_lang", old_lang) != old_lang or \
           cfg.get("voice_enabled", old_enabled) != old_enabled:
            self._voice.stop()
            self._voice = VoiceOutput(self._settings)

        # Recria monitor (idioma pode ter mudado)
        self._monitor = RealtimeMonitor(
            self._settings,
            on_message  = self._voice.speak,
            on_priority = lambda t: self._voice.speak(t, priority=True),
        )

    def _get_or_create_hud(self) -> HUD:
        if self._hud is None:
            self._hud = HUD()
            self._hud.apply_settings(self._settings)
        return self._hud

    def _on_data(self, d: dict):
        hud = self._get_or_create_hud()
        if not hud.isVisible():
            hud.show()
        self.btn_move.setEnabled(True)
        hud.update_data(d)
        if self._logger:
            self._logger.record(d)

        # monitoramento em tempo real → voz (só se ai_realtime_enabled)
        if self._settings.get("ai_realtime_enabled", True):
            self._monitor.check(d)

        # mantém car/track frescos para o nome do arquivo
        self._lap_recorder.update_meta(d.get("car") or "", d.get("track") or "")

        # detecta mudança de volta
        cur_lap = int(d.get("lap_count") or 0)
        if cur_lap != self._last_lap:
            if self._last_lap >= 0:
                self._lap_recorder.stop()   # salva volta anterior
                # enfileira análise da volta recém-concluída (background)
                if self._logger and self._last_lap > 0:
                    log.info("Volta %d concluída — enfileirando análise AI.", self._last_lap)
                    self._ai_coach.queue_lap(self._logger.path, self._last_lap)
            self._lap_recorder.start()      # começa gravação da nova volta
            log.debug("Nova volta: %d", cur_lap)
            self._last_lap = cur_lap

    def _on_status(self, text: str, state: str):
        self._set_status(text, state)
        log.info("Status: [%s] %s", state.upper(), text)
        if state == "live":
            self._logger   = RaceLogger()
            self._last_lap = -1             # reseta contador de volta
            log.info("Sessão iniciada — logger aberto: %s", self._logger.path)
        else:
            self.btn_ac.setEnabled(True)
            self.btn_move.setEnabled(False)
            if self._hud:
                self._hud.hide()
            if self._logger:
                self._logger.close()
                self._logger = None
            self._lap_recorder.stop()       # salva última volta da sessão
            self._last_lap = -1

    def _toggle_hud_edit(self):
        hud = self._get_or_create_hud()
        if not hud.isVisible():
            hud.show()

        if self._moving_hud:
            hud.lock()
            self.btn_move.setChecked(False)
            self._moving_hud = False
        else:
            hud.unlock()
            self.btn_move.setChecked(True)
            self._moving_hud = True

    def _check_ac_process(self):
        running = ac_is_running()
        if running:
            self._ac_gone_count = 0
            if not self._ac_was_running:
                self._ac_was_running = True
                self.btn_ac.setEnabled(False)
                self._set_status("Assetto Corsa aberto", "running")
        elif self._ac_was_running:
            self._ac_gone_count += 1
            if self._ac_gone_count >= 4:
                # AC fechou — reseta estado e fica vivo na bandeja
                self._ac_was_running = False
                self._ac_gone_count  = 0
                self.btn_ac.setEnabled(True)
                self.btn_move.setEnabled(False)
                self._set_status("Pronto para iniciar", "idle")
                if self._hud:
                    self._hud.hide()
                if self._logger:
                    self._logger.close()
                    self._logger = None

    def on_tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
                if self._cfg_panel.isVisible():
                    self._cfg_panel.hide()
                    self.btn_cfg.setChecked(False)
            else:
                self.show_launcher()

    def show_launcher(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        # Intercepta o botão de fechar (X) da janela ou close()
        # Em vez de matar o processo, apenas esconde a interface gráfica
        if self.tray_icon.isVisible():
            self.hide()
            if self._cfg_panel.isVisible():
                self._cfg_panel.hide()
                self.btn_cfg.setChecked(False)
            event.ignore() # Ignora o encerramento real do app
        else:
            event.accept()

    def _quit(self):
        self.tray_icon.hide()
        self._proc_timer.stop()
        self._receiver.stop()
        self._cfg_panel.close()
        self._lap_recorder.stop()
        if self._logger:
            self._logger.close()
        if self._hud:
            self._hud.close()
        self._voice.stop()
        # Para container em thread não-daemon e aguarda até 8s antes de sair
        t = threading.Thread(target=self._ai_coach.stop_container,
                             daemon=False, name="ai-coach-stop")
        t.start()
        t.join(timeout=8)
        QApplication.quit()

    # ── Drag para mover o launcher ──────────────────────────────────

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
            if self._cfg_panel.isVisible():
                geo = self.geometry()
                self._cfg_panel.move(geo.x() - self._cfg_panel.width() - 4, geo.y())

    def mouseReleaseEvent(self, e):
        self._drag_pos = None


if __name__ == "__main__":
    app = QApplication(sys.argv)
    # Evita que a aplicação feche por completo quando apenas escondemos a janela principal
    app.setQuitOnLastWindowClosed(False)
    
    launcher = Launcher()
    launcher.show()
    sys.exit(app.exec())
