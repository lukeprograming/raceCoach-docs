import sys
import os
import json

os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

from collections import deque

from PySide6.QtCore import Qt, QRect
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QHBoxLayout, QVBoxLayout, QGridLayout,
    QLabel, QProgressBar, QFrame, QPushButton
)
from PySide6.QtGui import QCursor, QPainter, QColor, QPainterPath

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hud_config.json")

STYLE = """
QMainWindow { background: transparent; }

QWidget#hud {
    background-color: rgba(10, 12, 18, 210);
    border: 1px solid rgba(100, 116, 139, 100);
    border-radius: 10px;
}
QWidget#edit_bar {
    background-color: rgba(30, 41, 59, 220);
    border-radius: 8px 8px 0 0;
}
QWidget#module {
    background-color: rgba(20, 24, 33, 160);
    border: 1px solid rgba(74, 85, 104, 70);
    border-radius: 7px;
}
QLabel { color: #e2e8f0; font-family: 'JetBrains Mono', 'Courier New', monospace; }
QLabel#title   { color: #475569; font-size: 9px; letter-spacing: 2px; }
QLabel#gear    { color: #f8fafc; font-size: 22px; font-weight: 900; }
QLabel#position  { color: #f8fafc; font-size: 14px; font-weight: 900; font-family: monospace; }
QLabel#gap_ahead  { color: #22c55e; font-size: 10px; font-family: monospace; }
QLabel#gap_behind { color: #ef4444; font-size: 10px; font-family: monospace; }
QLabel#speed   { color: #ffffff; font-size: 13px; font-weight: 900; }
QLabel#rpm_lbl { color: #64748b; font-size: 10px; font-family: 'JetBrains Mono', monospace; }
QLabel#info    { color: #cbd5e1; font-size: 10px; }
QLabel#best    { color: #a78bfa; font-size: 10px; font-weight: bold; }
QLabel#current { color: #34d399; font-size: 12px; font-weight: bold; }
QLabel#sector  { color: #94a3b8; font-size: 10px; font-family: monospace; }
QLabel#edit_hint { color: #64748b; font-size: 10px; font-family: monospace; }

QPushButton#lock_btn {
    background-color: #1d4ed8; color: #f8fafc;
    border: none; border-radius: 4px;
    padding: 3px 10px; font-size: 10px; font-family: monospace;
}
QPushButton#lock_btn:hover { background-color: #2563eb; }

QProgressBar {
    border: none; border-radius: 2px;
    background-color: rgba(30, 41, 59, 180);
    color: transparent;
}
QProgressBar#throttle::chunk { background-color: #22c55e; border-radius: 2px; }
QProgressBar#brake::chunk    { background-color: #ef4444; border-radius: 2px; }
QProgressBar#rpm::chunk      {
    background-color: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #3b82f6, stop:0.6 #f59e0b, stop:0.85 #ef4444
    );
    border-radius: 2px;
}
"""

def tyre_color(temp: float) -> str:
    if temp < 40:  return "#1d4ed8"
    if temp < 65:  return "#0369a1"
    if temp < 85:  return "#15803d"
    if temp < 100: return "#b45309"
    return "#b91c1c"

def fmt_ms(ms) -> str:
    if not ms or ms <= 0:
        return "--:--.---"
    ms = int(ms)
    m  = ms // 60000
    s  = (ms % 60000) / 1000.0
    return f"{m}:{s:06.3f}"

def load_config() -> dict:
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except:
        return {}

def save_config(data: dict):
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(data, f)
    except:
        pass


# ── Widgets ────────────────────────────────────────────────────────────────────

class TyreWidget(QWidget):
    def __init__(self, pos: str):
        super().__init__()
        self.setFixedSize(46, 52)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 3, 2, 3)
        layout.setSpacing(1)

        self.lbl_pos  = QLabel(pos)
        self.lbl_pos.setAlignment(Qt.AlignCenter)
        self.lbl_pos.setStyleSheet("font-size: 7px; color: #94a3b8; font-weight: bold;")

        self.lbl_core = QLabel("--°")
        self.lbl_core.setAlignment(Qt.AlignCenter)
        self.lbl_core.setStyleSheet("font-size: 12px; font-weight: bold; color: #f8fafc;")

        self.lbl_psi  = QLabel("--p")
        self.lbl_psi.setAlignment(Qt.AlignCenter)
        self.lbl_psi.setStyleSheet("font-size: 7px; color: #94a3b8;")

        for w in [self.lbl_pos, self.lbl_core, self.lbl_psi]:
            layout.addWidget(w)

        self._set_color("#1e293b")

    def _set_color(self, color: str):
        self.setStyleSheet(f"""
            background-color: {color};
            border-radius: 4px;
            border: 1px solid rgba(255,255,255,20);
        """)

    def update(self, core: float, psi: float):
        self.lbl_core.setText(f"{core:.0f}°")
        self.lbl_psi.setText(f"{psi:.1f}p")
        self._set_color(tyre_color(core))


class LeftModule(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 3, 4, 3)
        layout.setSpacing(3)

        self.fl = TyreWidget("FL")
        self.fr = TyreWidget("FR")
        self.rl = TyreWidget("RL")
        self.rr = TyreWidget("RR")
        for w in [self.fl, self.fr, self.rl, self.rr]:
            layout.addWidget(w)

    def update(self, d: dict):
        core = d.get("tyre_temp_core") or [0, 0, 0, 0]
        psi  = d.get("sm_tyre_pressure") or [0, 0, 0, 0]
        if len(core) >= 4 and len(psi) >= 4:
            self.fl.update(core[0], psi[0])
            self.fr.update(core[1], psi[1])
            self.rl.update(core[2], psi[2])
            self.rr.update(core[3], psi[3])


class GripMeter(QWidget):
    """G-meter 2D: eixo X = G lateral, eixo Y = G longitudinal (freio/aceleração)."""
    MAX_G = 2.5

    def __init__(self):
        super().__init__()
        self.setFixedSize(36, 36)
        self._gx = 0.0
        self._gy = 0.0

    def set_g(self, lateral: float, longitudinal: float):
        self._gx = max(-self.MAX_G, min(self.MAX_G, lateral))
        self._gy = max(-self.MAX_G, min(self.MAX_G, longitudinal))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w // 2, h // 2
        r = min(cx, cy) - 2

        # fundo e círculo externo
        p.setBrush(QColor(20, 24, 33))
        p.setPen(QColor(74, 85, 104, 120))
        p.drawEllipse(cx - r, cy - r, r * 2, r * 2)

        # círculos de referência em 1G e 2G
        for frac in (0.4, 0.8):
            rr = int(r * frac)
            p.setPen(QColor(74, 85, 104, 60))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(cx - rr, cy - rr, rr * 2, rr * 2)

        # cruzes de referência
        p.setPen(QColor(74, 85, 104, 60))
        p.drawLine(cx - r, cy, cx + r, cy)
        p.drawLine(cx, cy - r, cx, cy + r)

        # ponto do G atual
        px = int(cx - (self._gx / self.MAX_G) * r)
        py = int(cy - (self._gy / self.MAX_G) * r)  # Y invertido: freio sobe
        mag = (self._gx**2 + self._gy**2) ** 0.5 / self.MAX_G
        if   mag < 0.4: dot_color = QColor(34, 197, 94)
        elif mag < 0.7: dot_color = QColor(245, 158, 11)
        else:           dot_color = QColor(239, 68, 68)

        p.setBrush(dot_color)
        p.setPen(Qt.NoPen)
        p.drawEllipse(px - 4, py - 4, 8, 8)


class SlipIndicator(QWidget):
    """Barra U/O: positivo = understeer (direita), negativo = oversteer (esquerda)."""
    MAX_VAL = 1.2

    def __init__(self):
        super().__init__()
        self.setFixedSize(36, 12)
        self._val = 0.0

    def set_value(self, v: float):
        self._val = max(-self.MAX_VAL, min(self.MAX_VAL, v))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        mid = w // 2
        p.fillRect(0, 0, w, h, QColor(14, 17, 23))

        ratio  = abs(self._val) / self.MAX_VAL
        bar_w  = max(1, int(ratio * (mid - 1)))
        if   abs(self._val) < 0.25: col = QColor(34, 197, 94)
        elif abs(self._val) < 0.70: col = QColor(245, 158, 11)
        else:                        col = QColor(239, 68, 68)

        if self._val > 0:
            p.fillRect(mid, 2, bar_w, h - 4, col)
        else:
            p.fillRect(mid - bar_w, 2, bar_w, h - 4, col)

        p.fillRect(mid - 1, 0, 2, h, QColor(74, 85, 104, 160))

        p.setPen(QColor(71, 85, 104))
        font = p.font(); font.setPixelSize(6); p.setFont(font)
        p.drawText(1, h - 1, "OS")
        p.drawText(w - 10, h - 1, "US")


class _TraceCanvas(QWidget):
    """Canvas puro para o mini-trace de throttle/brake."""
    def __init__(self, thr: deque, brk: deque, samples: int):
        super().__init__()
        self._thr     = thr
        self._brk     = brk
        self._samples = samples

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(0, 0, w, h, QColor(14, 17, 23))

        thr = list(self._thr)
        brk = list(self._brk)
        n   = len(thr)
        if n < 2:
            return

        dx = w / (self._samples - 1)

        def _path_fill(values, from_bottom: bool) -> QPainterPath:
            path = QPainterPath()
            anchor_y = h if from_bottom else 0
            path.moveTo(0, anchor_y)
            for i, v in enumerate(values):
                y = (h - v * h) if from_bottom else (v * h)
                path.lineTo(i * dx, y)
            path.lineTo((n - 1) * dx, anchor_y)
            path.closeSubpath()
            return path

        # throttle: preenchimento verde, do fundo
        p.setBrush(QColor(34, 197, 94, 90))
        p.setPen(QColor(34, 197, 94, 200))
        p.drawPath(_path_fill(thr, from_bottom=True))

        # brake: preenchimento vermelho, do topo
        p.setBrush(QColor(239, 68, 68, 90))
        p.setPen(QColor(239, 68, 68, 200))
        p.drawPath(_path_fill(brk, from_bottom=False))

        # linha de referência central
        p.setPen(QColor(51, 65, 85, 100))
        p.drawLine(0, h // 2, w, h // 2)


class PedalTraceWidget(QWidget):
    """Mini-gráfico dos últimos 5 segundos de throttle e brake."""
    SAMPLES = 100   # 5s × 20Hz

    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        self.setFixedWidth(130)
        self._thr = deque([0.0] * self.SAMPLES, maxlen=self.SAMPLES)
        self._brk = deque([0.0] * self.SAMPLES, maxlen=self.SAMPLES)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(1)

        lbl = QLabel("TRACE 5s")
        lbl.setObjectName("title")
        lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(lbl)

        self._canvas = _TraceCanvas(self._thr, self._brk, self.SAMPLES)
        layout.addWidget(self._canvas, stretch=1)

    def push(self, throttle: float, brake: float):
        self._thr.append(max(0.0, min(1.0, throttle)))
        self._brk.append(max(0.0, min(1.0, brake)))
        self._canvas.update()


class CenterModule(QWidget):
    MAX_RPM = 8000

    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 2)
        outer.setSpacing(2)

        self.rpm_bar = QProgressBar()
        self.rpm_bar.setObjectName("rpm")
        self.rpm_bar.setFixedHeight(5)
        self.rpm_bar.setMaximum(1000)
        self.rpm_bar.setTextVisible(False)
        outer.addWidget(self.rpm_bar)

        mid = QHBoxLayout()
        mid.setSpacing(4)

        self.brake_bar = QProgressBar()
        self.brake_bar.setObjectName("brake")
        self.brake_bar.setOrientation(Qt.Vertical)
        self.brake_bar.setFixedWidth(8)
        self.brake_bar.setMinimumHeight(1)
        self.brake_bar.setMaximum(100)
        self.brake_bar.setTextVisible(False)
        mid.addWidget(self.brake_bar)

        self.gear_lbl = QLabel("N")
        self.gear_lbl.setObjectName("gear")
        self.gear_lbl.setAlignment(Qt.AlignCenter)
        mid.addWidget(self.gear_lbl)

        info = QVBoxLayout()
        info.setSpacing(0)
        self.speed_lbl = QLabel("0")
        self.speed_lbl.setObjectName("speed")
        self.speed_lbl.setAlignment(Qt.AlignCenter)
        self.rpm_lbl = QLabel("0 RPM")
        self.rpm_lbl.setObjectName("rpm_lbl")
        self.rpm_lbl.setAlignment(Qt.AlignCenter)
        info.addWidget(self.speed_lbl)
        info.addWidget(self.rpm_lbl)
        mid.addLayout(info)

        self.throttle_bar = QProgressBar()
        self.throttle_bar.setObjectName("throttle")
        self.throttle_bar.setOrientation(Qt.Vertical)
        self.throttle_bar.setFixedWidth(8)
        self.throttle_bar.setMinimumHeight(1)
        self.throttle_bar.setMaximum(100)
        self.throttle_bar.setTextVisible(False)
        mid.addWidget(self.throttle_bar)

        self.grip_meter = GripMeter()
        self.slip_indicator = SlipIndicator()
        gmeter_col = QVBoxLayout()
        gmeter_col.setSpacing(2)
        gmeter_col.setContentsMargins(0, 0, 0, 0)
        gmeter_col.addStretch()
        gmeter_col.addWidget(self.grip_meter, 0, Qt.AlignHCenter)
        gmeter_col.addWidget(self.slip_indicator, 0, Qt.AlignHCenter)
        gmeter_col.addStretch()
        mid.addLayout(gmeter_col)

        self._prev_heading = None

        outer.addLayout(mid)

    def update(self, d: dict):
        speed    = d.get("speed") or 0
        rpm      = d.get("rpm") or 0
        gear_raw = d.get("gear") or 0
        throttle = d.get("throttle") or 0
        brake    = d.get("brake") or 0
        accel_g  = d.get("accel_g") or [0, 0, 0]

        _GEAR = {0: "R", 1: "N"}
        self.gear_lbl.setText(_GEAR.get(gear_raw) or str(gear_raw - 1))
        self.speed_lbl.setText(f"{speed:.0f}")
        self.rpm_lbl.setText(f"{rpm:.0f} RPM")
        self.throttle_bar.setValue(int(throttle * 100))
        self.brake_bar.setValue(int(brake * 100))
        self.MAX_RPM = max(self.MAX_RPM, rpm + 100)
        self.rpm_bar.setValue(int(rpm / self.MAX_RPM * 1000))

        if isinstance(accel_g, list) and len(accel_g) >= 3:
            self.grip_meter.set_g(accel_g[0], accel_g[2])

        # understeer / oversteer via yaw rate
        heading  = d.get("sm_heading") or 0.0
        speed_ms = speed / 3.6
        lat_g    = accel_g[0] if isinstance(accel_g, list) and len(accel_g) > 0 else 0.0
        if self._prev_heading is not None and speed_ms > 5.0:
            dh = heading - self._prev_heading
            if dh >  3.14159: dh -= 6.28318
            if dh < -3.14159: dh += 6.28318
            yaw_rate    = dh / 0.05           # rad/s @ 20Hz
            centripetal = yaw_rate * speed_ms / 9.81
            # positivo = centripetal > lateral → oversteer
            # negativo = lateral > centripetal → understeer
            # invertido no display: US à direita, OS à esquerda
            balance = -(centripetal - lat_g)
            self.slip_indicator.set_value(balance)
        else:
            self.slip_indicator.set_value(0.0)
        self._prev_heading = heading


class DeltaBar(QWidget):
    """Barra horizontal: centro = zero, esquerda verde = mais rápido, direita vermelha = mais lento."""
    MAX_DELTA = 2000  # ms

    def __init__(self):
        super().__init__()
        self.setFixedSize(64, 6)
        self._delta_ms = 0

    def set_delta(self, delta_ms: float):
        self._delta_ms = max(-self.MAX_DELTA, min(self.MAX_DELTA, delta_ms))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        mid  = w // 2

        p.fillRect(0, 0, w, h, QColor(30, 41, 59))

        ratio  = abs(self._delta_ms) / self.MAX_DELTA
        bar_w  = max(1, int(ratio * mid))
        color  = QColor(239, 68, 68) if self._delta_ms > 0 else QColor(34, 197, 94)

        if self._delta_ms > 0:
            p.fillRect(mid, 1, bar_w, h - 2, color)
        else:
            p.fillRect(mid - bar_w, 1, bar_w, h - 2, color)

        p.fillRect(mid, 0, 1, h, QColor(100, 116, 139))


def _sector_cell(color="#cbd5e1") -> QLabel:
    l = QLabel("--:--.---")
    l.setAlignment(Qt.AlignCenter)
    l.setStyleSheet(f"font-size: 10px; font-family: 'JetBrains Mono', monospace; color: {color};")
    return l


class RightModule(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(2)

        # ── linha 1: tempo atual + delta bar + volta + melhor geral ──
        top = QHBoxLayout()
        top.setSpacing(6)
        self.lbl_current = QLabel("--:--.---")
        self.lbl_current.setObjectName("current")
        self.delta_bar = DeltaBar()
        self.lbl_lap   = QLabel("V.0")
        self.lbl_lap.setObjectName("info")
        self.lbl_best  = QLabel("M --:--.---")
        self.lbl_best.setObjectName("best")
        self.lbl_overall = QLabel("🏆 --:--.---")
        self.lbl_overall.setStyleSheet(
            "font-size: 10px; color: #f59e0b; font-family: monospace;")
        top.addWidget(self.lbl_current)
        top.addWidget(self.delta_bar)
        top.addWidget(self.lbl_lap)
        top.addStretch()
        top.addWidget(self.lbl_best)
        top.addWidget(self.lbl_overall)
        layout.addLayout(top)

        # ── container dos setores (sep + grade + sep) — togável via apply_settings ──
        self._sector_widget = QWidget()
        sw = QVBoxLayout(self._sector_widget)
        sw.setContentsMargins(0, 0, 0, 0)
        sw.setSpacing(2)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: rgba(100,116,139,40);")
        sw.addWidget(sep)

        # ── grade de setores: 4 linhas × 4 colunas ──
        #    header │ S1 │ S2 │ S3
        #    V.N    │ .. │ .. │ ●
        #    V.N-1  │ .. │ .. │ ..
        #    V.N-2  │ .. │ .. │ ..
        grid = QGridLayout()
        grid.setSpacing(4)
        grid.setContentsMargins(0, 0, 0, 0)

        for col, txt in enumerate(["", "S1", "S2", "S3"], 0):
            h = QLabel(txt)
            h.setAlignment(Qt.AlignCenter)
            h.setStyleSheet("font-size: 9px; color: #475569; font-weight: bold; font-family: monospace;")
            grid.addWidget(h, 0, col)

        # rótulos de volta (coluna 0)
        self.lbl_v = [QLabel(f"V.{i}") for i in range(3)]
        for r, l in enumerate(self.lbl_v, 1):
            l.setStyleSheet("font-size: 9px; color: #475569; font-family: monospace;")
            grid.addWidget(l, r, 0)

        # células de setor — self.cells[row][col] row=0..2, col=0..2 → S1/S2/S3
        self.cells = []
        for r in range(3):
            row_cells = []
            for c in range(3):
                lbl = _sector_cell()
                grid.addWidget(lbl, r + 1, c + 1)
                row_cells.append(lbl)
            self.cells.append(row_cells)

        sw.addLayout(grid)

        sep2 = QFrame()
        sep2.setFrameShape(QFrame.HLine)
        sep2.setStyleSheet("color: rgba(100,116,139,40);")
        sw.addWidget(sep2)

        self._sector_widget.hide()   # oculto por padrão; settings.json pode ligar
        layout.addWidget(self._sector_widget)

        # ── combustível + pit ──
        bot = QHBoxLayout()
        self.lbl_fuel = QLabel("COMB -- L")
        self.lbl_fuel.setObjectName("info")
        self.lbl_pit  = QLabel("")
        self.lbl_pit.setStyleSheet("color: #facc15; font-size: 10px; font-family: monospace;")
        bot.addWidget(self.lbl_fuel)
        bot.addStretch()
        bot.addWidget(self.lbl_pit)
        layout.addLayout(bot)

    def set_sectors_visible(self, v: bool):
        self._sector_widget.setVisible(v)

    def _fmt_cell(self, lbl: QLabel, time_ms: float, is_current: bool = False,
                  in_progress: bool = False):
        if in_progress:
            lbl.setText(f"● {fmt_ms(time_ms)}")
            lbl.setStyleSheet(
                "font-size: 10px; font-family: monospace; color: #f59e0b;")
        elif time_ms > 0:
            lbl.setText(fmt_ms(time_ms))
            color = "#34d399" if is_current else "#cbd5e1"
            lbl.setStyleSheet(f"font-size: 10px; font-family: monospace; color: {color};")
        else:
            lbl.setText("--:--.---")
            lbl.setStyleSheet(
                "font-size: 10px; font-family: monospace; color: #334155;")

    def update(self, d: dict):
        cur     = d.get("sm_current_time_ms") or 0
        best    = d.get("sm_best_time_ms") or d.get("best_lap_ms") or 0
        overall = d.get("best_overall_ms") or 0
        lap     = d.get("lap_count") or 0
        fuel    = d.get("sm_fuel")
        pit     = d.get("sm_is_in_pit") or d.get("sm_is_in_pit_lane") or 0
        idx     = d.get("sm_sector_index") or 0

        # setores da volta atual
        s0 = [d.get("s1_ms") or 0, d.get("s2_ms") or 0, d.get("s3_ms") or 0]
        # volta anterior e 2 voltas atrás (enviados pelo RaceCoach.py)
        s1 = [d.get("h1_s1") or 0, d.get("h1_s2") or 0, d.get("h1_s3") or 0]
        s2 = [d.get("h2_s1") or 0, d.get("h2_s2") or 0, d.get("h2_s3") or 0]

        # tempo decorrido no setor atual
        done_ms = sum(s0[i] for i in range(idx) if s0[i] > 0)
        elapsed = max(0, cur - done_ms)

        delta_ms = (cur - best) if (cur > 0 and best > 0) else 0
        self.delta_bar.set_delta(delta_ms)

        self.lbl_current.setText(fmt_ms(cur))
        self.lbl_lap.setText(f"V.{lap}")
        self.lbl_best.setText(f"M {fmt_ms(best)}")
        self.lbl_overall.setText(f"🏆 {fmt_ms(overall)}" if overall > 0 else "🏆 --:--.---")
        self.lbl_fuel.setText(f"COMB {fuel:.1f}L" if fuel is not None else "COMB --L")
        self.lbl_pit.setText("■ PIT" if pit else "")

        # rótulos de volta
        self.lbl_v[0].setText(f"V.{lap}")
        self.lbl_v[1].setText(f"V.{max(0,lap-1)}")
        self.lbl_v[2].setText(f"V.{max(0,lap-2)}")

        # preenche células
        for c in range(3):
            in_prog = (c == idx) and (s0[c] == 0)
            self._fmt_cell(self.cells[0][c], elapsed if in_prog else s0[c],
                           is_current=True, in_progress=in_prog)
            self._fmt_cell(self.cells[1][c], s1[c])
            self._fmt_cell(self.cells[2][c], s2[c])


# ── Compact mode widgets ───────────────────────────────────────────────────────

class AvgTyreWidget(QWidget):
    """Temperatura média dos 4 pneus — bloco compacto."""
    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        self.setFixedWidth(62)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(1)

        lbl_title = QLabel("PNEUS")
        lbl_title.setObjectName("title")
        lbl_title.setAlignment(Qt.AlignCenter)

        self.lbl_temp = QLabel("--°")
        self.lbl_temp.setAlignment(Qt.AlignCenter)
        self._base_style = "font-size: 18px; font-weight: bold; font-family: monospace; color: "
        self.lbl_temp.setStyleSheet(self._base_style + "#f8fafc;")

        self.lbl_compound = QLabel("--")
        self.lbl_compound.setObjectName("info")
        self.lbl_compound.setAlignment(Qt.AlignCenter)

        for w in [lbl_title, self.lbl_temp, self.lbl_compound]:
            layout.addWidget(w)

    def update(self, d: dict):
        core     = d.get("tyre_temp_core") or [0, 0, 0, 0]
        compound = (d.get("sm_tyre_compound") or "--").strip()
        if any(t > 0 for t in core):
            avg = sum(core) / len(core)
            self.lbl_temp.setText(f"{avg:.0f}°")
            self.lbl_temp.setStyleSheet(self._base_style + tyre_color(avg) + ";")
        self.lbl_compound.setText(compound or "--")


class MiniTimesWidget(QWidget):
    """Tempos compactos: atual + último + melhor."""
    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        self.setFixedWidth(148)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(1)

        self.lbl_cur  = QLabel("--:--.---")
        self.lbl_cur.setObjectName("current")
        self.lbl_cur.setAlignment(Qt.AlignCenter)

        self.lbl_last = QLabel("U --:--.---")
        self.lbl_last.setObjectName("info")
        self.lbl_last.setAlignment(Qt.AlignCenter)

        self.lbl_best = QLabel("M --:--.---")
        self.lbl_best.setObjectName("best")
        self.lbl_best.setAlignment(Qt.AlignCenter)

        for w in [self.lbl_cur, self.lbl_last, self.lbl_best]:
            layout.addWidget(w)

    def update(self, d: dict):
        cur  = d.get("sm_current_time_ms") or 0
        last = d.get("sm_last_time_ms") or 0
        best = d.get("sm_best_time_ms") or d.get("best_lap_ms") or 0
        self.lbl_cur.setText(fmt_ms(cur))
        self.lbl_last.setText(f"U {fmt_ms(last)}")
        self.lbl_best.setText(f"M {fmt_ms(best)}")


class CompactCenterModule(QWidget):
    """Centro compacto: barras de pedal flanqueando coluna marcha/velocidade/rpm."""
    MAX_RPM = 8000

    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 2)
        outer.setSpacing(4)

        self.brake_bar = QProgressBar()
        self.brake_bar.setObjectName("brake")
        self.brake_bar.setOrientation(Qt.Vertical)
        self.brake_bar.setFixedWidth(10)
        self.brake_bar.setMinimumHeight(1)
        self.brake_bar.setMaximum(100)
        self.brake_bar.setTextVisible(False)
        outer.addWidget(self.brake_bar)

        col = QVBoxLayout()
        col.setSpacing(1)

        self.gear_lbl = QLabel("N")
        self.gear_lbl.setObjectName("gear")
        self.gear_lbl.setAlignment(Qt.AlignCenter)

        self.speed_lbl = QLabel("0")
        self.speed_lbl.setObjectName("speed")
        self.speed_lbl.setAlignment(Qt.AlignCenter)

        self.rpm_bar = QProgressBar()
        self.rpm_bar.setObjectName("rpm")
        self.rpm_bar.setFixedHeight(5)
        self.rpm_bar.setMaximum(1000)
        self.rpm_bar.setTextVisible(False)

        col.addWidget(self.gear_lbl)
        col.addWidget(self.speed_lbl)
        col.addWidget(self.rpm_bar)
        outer.addLayout(col)

        self.throttle_bar = QProgressBar()
        self.throttle_bar.setObjectName("throttle")
        self.throttle_bar.setOrientation(Qt.Vertical)
        self.throttle_bar.setFixedWidth(10)
        self.throttle_bar.setMinimumHeight(1)
        self.throttle_bar.setMaximum(100)
        self.throttle_bar.setTextVisible(False)
        outer.addWidget(self.throttle_bar)

    def update(self, d: dict):
        speed    = d.get("speed") or 0
        rpm      = d.get("rpm") or 0
        gear_raw = d.get("gear") or 0
        throttle = d.get("throttle") or 0
        brake    = d.get("brake") or 0

        _GEAR = {0: "R", 1: "N"}
        self.gear_lbl.setText(_GEAR.get(gear_raw) or str(gear_raw - 1))
        self.speed_lbl.setText(f"{speed:.0f}")
        self.throttle_bar.setValue(int(throttle * 100))
        self.brake_bar.setValue(int(brake * 100))
        self.MAX_RPM = max(self.MAX_RPM, rpm + 100)
        self.rpm_bar.setValue(int(rpm / self.MAX_RPM * 1000))


class CompactModule(QWidget):
    """HUD compacto (~480px): avg_tyre | pedal+marcha+vel+rpm | tempos."""
    def __init__(self):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 3, 8, 3)
        row.setSpacing(6)

        self.avg_tyre = AvgTyreWidget()
        self.center   = CompactCenterModule()
        self.times    = MiniTimesWidget()

        row.addWidget(self.avg_tyre)
        row.addWidget(self.center, stretch=1)
        row.addWidget(self.times)

    def update(self, d: dict):
        self.avg_tyre.update(d)
        self.center.update(d)
        self.times.update(d)


class PositionModule(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("module")
        self.setFixedWidth(70)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 3, 5, 3)
        layout.setSpacing(1)

        self.lbl_pos = QLabel("P--/--")
        self.lbl_pos.setObjectName("position")
        self.lbl_pos.setAlignment(Qt.AlignCenter)

        self.lbl_ahead = QLabel("↑ ---")
        self.lbl_ahead.setObjectName("gap_ahead")
        self.lbl_ahead.setAlignment(Qt.AlignCenter)

        self.lbl_behind = QLabel("↓ ---")
        self.lbl_behind.setObjectName("gap_behind")
        self.lbl_behind.setAlignment(Qt.AlignCenter)

        for w in [self.lbl_pos, self.lbl_ahead, self.lbl_behind]:
            layout.addWidget(w)

    def update(self, d: dict):
        pos   = d.get("rt_position") or d.get("position") or 0
        cars  = d.get("cars") or 0
        ahead  = d.get("gap_ahead_s") or 0.0
        behind = d.get("gap_behind_s") or 0.0

        self.lbl_pos.setText(f"P{pos}/{cars}" if pos and cars else "P--/--")
        self.lbl_ahead.setText(f"↑{ahead:.1f}s" if ahead > 0 else "↑ ---")
        self.lbl_behind.setText(f"↓{behind:.1f}s" if behind > 0 else "↓ ---")


# ── HUD principal ──────────────────────────────────────────────────────────────

_EDGE = 8   # pixels da borda que ativam resize

class HUD(QMainWindow):
    def __init__(self):
        super().__init__()
        self._edit_mode  = False
        self._drag_pos   = None
        self._resize_dir = None   # "r", "b", "rb"
        self._resize_origin = None
        self._resize_geom   = None
        self._cfg        = load_config()
        self._mode       = "full"

        self._apply_flags(locked=True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(STYLE)
        self._build_ui()
        self._restore_geometry()

    def _apply_flags(self, locked: bool):
        flags = Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        if locked:
            flags |= Qt.WindowTransparentForInput
        self.setWindowFlags(flags)

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("hud")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # barra de edição (visível só no modo mover)
        self._edit_bar = QWidget()
        self._edit_bar.setObjectName("edit_bar")
        self._edit_bar.setFixedHeight(26)
        edit_row = QHBoxLayout(self._edit_bar)
        edit_row.setContentsMargins(10, 2, 10, 2)

        hint = QLabel("☰  Arraste para mover  |  Borda direita para redimensionar")
        hint.setObjectName("edit_hint")
        lock_btn = QPushButton("Travar HUD")
        lock_btn.setObjectName("lock_btn")
        lock_btn.clicked.connect(self.lock)

        edit_row.addWidget(hint)
        edit_row.addStretch()
        edit_row.addWidget(lock_btn)
        self._edit_bar.hide()
        outer.addWidget(self._edit_bar)

        # ── Full mode ──────────────────────────────────────────────────────────
        self._full_widget = QWidget()
        modules_row = QHBoxLayout(self._full_widget)
        modules_row.setContentsMargins(8, 6, 8, 6)
        modules_row.setSpacing(6)

        self.position = PositionModule()
        self.left   = LeftModule()
        self.center = CenterModule()
        self.trace  = PedalTraceWidget()
        self.right  = RightModule()
        modules_row.addWidget(self.position)
        modules_row.addWidget(self.left,   stretch=2)
        modules_row.addWidget(self.center, stretch=2)
        modules_row.addWidget(self.trace)
        modules_row.addWidget(self.right,  stretch=3)
        outer.addWidget(self._full_widget)

        # ── Compact mode ────────────────────────────────────────────────────────
        self.compact = CompactModule()
        self.compact.hide()
        outer.addWidget(self.compact)

    def _restore_geometry(self):
        cfg = self._cfg
        if "x" in cfg and "y" in cfg:
            self.move(cfg["x"], cfg["y"])
        else:
            self._position_default()
        if "w" in cfg and "h" in cfg:
            self.resize(cfg["w"], cfg["h"])
        else:
            sw = QApplication.primaryScreen().geometry().width()
            self.resize(sw, 70)

    def _position_default(self):
        screen = QApplication.primaryScreen().geometry()
        self.move(0, screen.height() - 70 - 60)

    def set_mode(self, mode: str):
        self._mode = mode
        if mode == "compact":
            self._full_widget.hide()
            self.compact.show()
            if self.width() > 500:
                self.resize(480, self.height())
        else:
            self.compact.hide()
            self._full_widget.show()
            if self.width() < 800:
                sw = QApplication.primaryScreen().geometry().width()
                self.resize(sw, self.height())

    def unlock(self):
        self._edit_mode = True
        self._apply_flags(locked=False)
        self.show()
        self._edit_bar.show()
        self.setMouseTracking(True)
        self.centralWidget().setMouseTracking(True)

    def lock(self):
        self._edit_mode = False
        self._apply_flags(locked=True)
        self.show()
        self._edit_bar.hide()
        self.setMouseTracking(False)
        geo = self.geometry()
        save_config({"x": geo.x(), "y": geo.y(),
                     "w": geo.width(), "h": geo.height()})

    def update_data(self, d: dict):
        self.position.update(d)
        self.left.update(d)
        self.center.update(d)
        self.trace.push(d.get("throttle") or 0.0, d.get("brake") or 0.0)
        self.right.update(d)
        self.compact.update(d)

    def apply_settings(self, cfg: dict):
        self.set_mode(cfg.get("mode", "full"))
        self.position.setVisible(cfg.get("position", True))
        self.left.setVisible(cfg.get("tyres", True))
        self.center.grip_meter.setVisible(cfg.get("gmeter", True))
        self.center.slip_indicator.setVisible(cfg.get("slip", True))
        self.trace.setVisible(cfg.get("trace", True))
        self.right.set_sectors_visible(cfg.get("sectors", False))

    def _edge_at(self, pos) -> str | None:
        """Retorna qual borda o ponto local toca: 'r', 'b', 'rb' ou None."""
        x, y, w, h = pos.x(), pos.y(), self.width(), self.height()
        right  = x >= w - _EDGE
        bottom = y >= h - _EDGE
        if right and bottom: return "rb"
        if right:  return "r"
        if bottom: return "b"
        return None

    def mousePressEvent(self, e):
        if not self._edit_mode or e.button() != Qt.LeftButton:
            return
        edge = self._edge_at(e.position().toPoint())
        if edge:
            self._resize_dir    = edge
            self._resize_origin = e.globalPosition().toPoint()
            self._resize_geom   = self.geometry()
        else:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if not self._edit_mode:
            return
        pos = e.position().toPoint()
        # atualiza cursor conforme borda
        if not e.buttons():
            edge = self._edge_at(pos)
            cursors = {"rb": Qt.SizeFDiagCursor, "r": Qt.SizeHorCursor, "b": Qt.SizeVerCursor}
            self.setCursor(QCursor(cursors.get(edge, Qt.ArrowCursor)))
            return
        # resize
        if self._resize_dir and self._resize_origin and self._resize_geom:
            delta = e.globalPosition().toPoint() - self._resize_origin
            g     = self._resize_geom
            nw    = max(400, g.width()  + delta.x()) if "r" in self._resize_dir else g.width()
            nh    = max(70,  g.height() + delta.y()) if "b" in self._resize_dir else g.height()
            self.resize(nw, nh)
        # move
        elif self._drag_pos:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos      = None
        self._resize_dir    = None
        self._resize_origin = None
        self._resize_geom   = None
        self.setCursor(QCursor(Qt.ArrowCursor))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    hud = HUD()
    hud.show()
    hud.update_data({
        "speed": 187.3, "gear": 4, "rpm": 6200,
        "throttle": 0.85, "brake": 0.12,
        "tyre_temp_core":    [72.0, 75.0, 79.0, 81.0],
        "sm_tyre_pressure":  [27.2, 27.5, 26.8, 27.0],
        "sm_tyre_compound":  "SM",
        "sm_current_time_ms": 87432,
        "sm_last_time_ms":    107532,
        "sm_best_time_ms":    106910,
        "sm_fuel": 38.5, "lap_count": 3,
        "sm_sector_index": 1, "sm_is_in_pit": 0,
        "s1_ms": 34210, "s2_ms": 38540, "s3_ms": 0,
        "accel_g": [-1.2, 0.0, 0.4],
        "sm_heading": 0.42,
        "rt_position": 3, "position": 3, "cars": 8,
        "gap_ahead_s": 1.4, "gap_behind_s": 2.7,
    })
    sys.exit(app.exec())
