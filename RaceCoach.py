import ac
import acsys
import socket
import json
import os
import mmap
import ctypes
from ctypes import c_int32, c_float, c_wchar

RECEIVER_IP   = "127.0.0.1"
RECEIVER_PORT = 9001
SEND_INTERVAL = 0.05
tempo_acumulado = 0.0
udp_socket = None
update_count = 0

sector_times      = [0, 0, 0]   # S1, S2, S3 da volta atual
last_sector_index = -1
last_lap_count    = -1
lap_history       = []          # últimas 2 voltas completas [[s1,s2,s3], ...]

DEBUG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.txt")


# ─────────────────────────────────────────────
# Helpers existentes — NÃO MEXER
# ─────────────────────────────────────────────

def _cs(car_id, key):
    try:
        val = ac.getCarState(car_id, key)
        return list(val) if isinstance(val, tuple) else val
    except:
        return None


def _fn(fn, *args):
    try:
        return fn(*args)
    except:
        return None


# ─────────────────────────────────────────────
# Shared Memory Reader — isolado, falha segura
# ─────────────────────────────────────────────

class SPageFilePhysics(ctypes.Structure):
    _pack_ = 4
    _fields_ = [
        ('packetId',              c_int32),
        ('gas',                   c_float),
        ('brake',                 c_float),
        ('fuel',                  c_float),
        ('gear',                  c_int32),
        ('rpms',                  c_int32),
        ('steerAngle',            c_float),
        ('speedKmh',              c_float),
        ('velocity',              c_float * 3),
        ('accG',                  c_float * 3),
        ('wheelSlip',             c_float * 4),
        ('wheelLoad',             c_float * 4),
        ('wheelsPressure',        c_float * 4),
        ('wheelAngularSpeed',     c_float * 4),
        ('tyreWear',              c_float * 4),
        ('tyreDirtyLevel',        c_float * 4),
        ('tyreCoreTemperature',   c_float * 4),
        ('camberRAD',             c_float * 4),
        ('suspensionTravel',      c_float * 4),
        ('drs',                   c_float),
        ('tc',                    c_float),
        ('heading',               c_float),
        ('pitch',                 c_float),
        ('roll',                  c_float),
        ('cgHeight',              c_float),
        ('carDamage',             c_float * 5),
        ('numberOfTyresOut',      c_int32),
        ('pitLimiterOn',          c_int32),
        ('abs',                   c_float),
        ('kersCharge',            c_float),
        ('kersInput',             c_float),
        ('autoShifterOn',         c_int32),
        ('rideHeight',            c_float * 2),
        ('turboBoost',            c_float),
        ('ballast',               c_float),
        ('airDensity',            c_float),
        ('airTemp',               c_float),
        ('roadTemp',              c_float),
        ('localAngularVel',       c_float * 3),
        ('finalFF',               c_float),
        ('performanceMeter',      c_float),
        ('engineBrake',           c_int32),
        ('ersRecoveryLevel',      c_int32),
        ('ersPowerLevel',         c_int32),
        ('ersHeatCharging',       c_int32),
        ('ersIsCharging',         c_int32),
        ('kersCurrentKJ',         c_float),
        ('drsAvailable',          c_int32),
        ('drsEnabled',            c_int32),
        ('brakeTemp',             c_float * 4),
        ('clutch',                c_float),
        ('tyreTempI',             c_float * 4),
        ('tyreTempM',             c_float * 4),
        ('tyreTempO',             c_float * 4),
        ('isAIControlled',        c_int32),
        ('tyreContactPoint',      (c_float * 4) * 3),
        ('tyreContactNormal',     (c_float * 4) * 3),
        ('tyreContactHeading',    (c_float * 4) * 3),
        ('brakeBias',             c_float),
        ('localVelocity',         c_float * 3),
    ]


class SPageFileGraphic(ctypes.Structure):
    _pack_ = 4
    _fields_ = [
        ('packetId',              c_int32),
        ('status',                c_int32),
        ('session',               c_int32),
        ('currentTime',           c_wchar * 15),
        ('lastTime',              c_wchar * 15),
        ('bestTime',              c_wchar * 15),
        ('split',                 c_wchar * 15),
        ('completedLaps',         c_int32),
        ('position',              c_int32),
        ('iCurrentTime',          c_int32),
        ('iLastTime',             c_int32),
        ('iBestTime',             c_int32),
        ('sessionTimeLeft',       c_float),
        ('distanceTraveled',      c_float),
        ('isInPit',               c_int32),
        ('currentSectorIndex',    c_int32),
        ('lastSectorTime',        c_int32),
        ('numberOfLaps',          c_int32),
        ('tyreCompound',          c_wchar * 33),
        ('replayTimeMultiplier',  c_float),
        ('normalizedCarPosition', c_float),
        ('carCoordinates',        c_float * 3),
        ('penaltyTime',           c_float),
        ('flags',                 c_int32),
        ('idealLineOn',           c_int32),
        ('isInPitLane',           c_int32),
        ('surfaceGrip',           c_float),
        ('mandatoryPitDone',      c_int32),
        ('windSpeed',             c_float),
        ('windDirection',         c_float),
    ]


class SPageFileStatic(ctypes.Structure):
    _pack_ = 4
    _fields_ = [
        ('smVersion',        c_wchar * 15),
        ('acVersion',        c_wchar * 15),
        ('numberOfSessions', c_int32),
        ('numCars',          c_int32),
        ('carModel',         c_wchar * 33),
        ('track',            c_wchar * 33),
        ('trackConfiguration', c_wchar * 33),
    ]


class SharedMemReader:
    def __init__(self):
        self._ok = False
        self._phys_mmap = None
        self._gfx_mmap  = None
        self._stat_mmap = None
        try:
            self._phys_mmap = mmap.mmap(0, ctypes.sizeof(SPageFilePhysics),  "acpmf_physics")
            self._gfx_mmap  = mmap.mmap(0, ctypes.sizeof(SPageFileGraphic), "acpmf_graphics")
            self._phys = SPageFilePhysics.from_buffer(self._phys_mmap)
            self._gfx  = SPageFileGraphic.from_buffer(self._gfx_mmap)
            self._ok = True
            with open(DEBUG_FILE, "a") as f:
                f.write("SharedMemReader: OK\n")
        except Exception as e:
            with open(DEBUG_FILE, "a") as f:
                f.write("SharedMemReader ERRO init: {}\n".format(e))
        try:
            self._stat_mmap = mmap.mmap(0, ctypes.sizeof(SPageFileStatic), "acpmf_static")
            self._stat = SPageFileStatic.from_buffer(self._stat_mmap)
            with open(DEBUG_FILE, "a") as f:
                f.write("SharedMemReader static: OK\n")
        except Exception as e:
            self._stat_mmap = None
            with open(DEBUG_FILE, "a") as f:
                f.write("SharedMemReader static ERRO: {}\n".format(e))

    def read(self):
        if not self._ok:
            return {}
        try:
            p = self._phys
            g = self._gfx
            result = {
                "sm_fuel":             p.fuel,
                "sm_brake_temp":       list(p.brakeTemp),
                "sm_tyre_pressure":    list(p.wheelsPressure),
                "sm_tyre_temp_inner":  list(p.tyreTempI),
                "sm_tyre_temp_middle": list(p.tyreTempM),
                "sm_tyre_temp_outer":  list(p.tyreTempO),
                "sm_tyre_wear":        list(p.tyreWear),
                "sm_heading":          p.heading,
                "sm_pitch":            p.pitch,
                "sm_roll":             p.roll,
                "sm_air_temp":         p.airTemp,
                "sm_road_temp":        p.roadTemp,
                "sm_brake_bias":       p.brakeBias,
                "sm_abs":              p.abs,
                "sm_tc":               p.tc,
                "sm_drs":              p.drs,
                "sm_car_damage":       list(p.carDamage),
                "sm_tyre_compound":    g.tyreCompound,
                "sm_is_in_pit":        g.isInPit,
                "sm_is_in_pit_lane":   g.isInPitLane,
                "sm_session_time_left":g.sessionTimeLeft,
                "sm_distance_traveled":g.distanceTraveled,
                "sm_current_time_ms":  g.iCurrentTime,
                "sm_last_time_ms":     g.iLastTime,
                "sm_best_time_ms":     g.iBestTime,
                "sm_sector_index":     g.currentSectorIndex,
                "sm_last_sector_ms":   g.lastSectorTime,
                "car_coords":          list(g.carCoordinates),
            }
            if self._stat_mmap is not None:
                try:
                    s = self._stat
                    result["car"]          = s.carModel or ""
                    result["track"]        = s.track or ""
                    result["track_config"] = s.trackConfiguration or ""
                except Exception as e:
                    with open(DEBUG_FILE, "a") as f:
                        f.write("SharedMemReader static read ERRO: {}\n".format(e))
            return result
        except Exception as e:
            with open(DEBUG_FILE, "a") as f:
                f.write("SharedMemReader ERRO read: {}\n".format(e))
            return {}

    def close(self):
        try:
            if self._phys_mmap:
                self._phys_mmap.close()
            if self._gfx_mmap:
                self._gfx_mmap.close()
            if self._stat_mmap:
                self._stat_mmap.close()
        except:
            pass


sm_reader = None


# ─────────────────────────────────────────────
# Callbacks do AC
# ─────────────────────────────────────────────

def acMain(ac_version):
    global udp_socket, sm_reader
    app = ac.newApp("RaceCoach")
    ac.setSize(app, 200, 40)
    ac.setTitle(app, "RaceCoach")
    try:
        udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        with open(DEBUG_FILE, "w") as f:
            f.write("acMain OK — socket criado\n")
    except Exception as e:
        with open(DEBUG_FILE, "w") as f:
            f.write("acMain ERRO socket: {}\n".format(e))
    sm_reader = SharedMemReader()
    return "RaceCoach"


def acUpdate(deltaT):
    global udp_socket, tempo_acumulado, update_count
    update_count += 1
    tempo_acumulado += deltaT
    if tempo_acumulado < SEND_INTERVAL:
        return
    tempo_acumulado = 0.0

    try:
        # ── bloco original — NÃO MEXER ──────────────────
        dados = {
            "speed":    _cs(0, acsys.CS.SpeedKMH),
            "gear":     _cs(0, acsys.CS.Gear),
            "rpm":      _cs(0, acsys.CS.RPM),
            "throttle": _cs(0, acsys.CS.Gas),
            "brake":    _cs(0, acsys.CS.Brake),
            "clutch":   _cs(0, acsys.CS.Clutch),
            "steer":    _cs(0, acsys.CS.Steer),
            "spline":   _cs(0, acsys.CS.NormalizedSplinePosition),
            "turbo":    _cs(0, acsys.CS.TurboBoost),
            "accel_g":  _cs(0, acsys.CS.AccG),
            "velocity": _cs(0, acsys.CS.Velocity),
            "tyre_temp_core": _cs(0, acsys.CS.CurrentTyresCoreTemp),
            "tyre_slip":      _cs(0, acsys.CS.TyreSlip),
            "suspension":     _cs(0, acsys.CS.SuspensionTravel),
            "last_lap_ms": _cs(0, acsys.CS.LastLap),
            "best_lap_ms": _cs(0, acsys.CS.BestLap),
            "lap_count":   _cs(0, acsys.CS.LapCount),
            "position":    _fn(ac.getCarLeaderboardPosition, 0),
            "rt_position": _fn(ac.getCarRealTimeLeaderboardPosition, 0),
            "cars":        _fn(ac.getCarsCount),
            "car":         _fn(ac.getCarName, 0),
            "track":       _fn(ac.getTrackName),
            "track_config":_fn(ac.getTrackConfiguration),
        }
        # ── fim bloco original ───────────────────────────

        # shared memory: se falhar, dados originais ainda vão
        if sm_reader:
            dados.update(sm_reader.read())

        # rastreamento de setores e histórico de voltas
        global last_sector_index, sector_times, last_lap_count, lap_history
        cur_sector = dados.get("sm_sector_index") or 0
        cur_lap    = dados.get("lap_count") or 0

        if last_sector_index != -1 and cur_sector != last_sector_index:
            sector_times[last_sector_index] = dados.get("sm_last_sector_ms") or 0
            if cur_sector == 0:
                # volta completa — salva no histórico e zera
                if any(t > 0 for t in sector_times):
                    lap_history.insert(0, list(sector_times))
                    if len(lap_history) > 2:
                        lap_history.pop()
                sector_times = [0, 0, 0]

        last_sector_index = cur_sector
        last_lap_count    = cur_lap

        dados["s1_ms"] = sector_times[0]
        dados["s2_ms"] = sector_times[1]
        dados["s3_ms"] = sector_times[2]

        # histórico: h1 = volta anterior, h2 = 2 voltas atrás
        for hi, hist in enumerate(lap_history, 1):
            dados["h%d_s1" % hi] = hist[0]
            dados["h%d_s2" % hi] = hist[1]
            dados["h%d_s3" % hi] = hist[2]

        # melhor tempo entre todos os carros na sessão
        n_cars = dados.get("cars") or 1
        best_overall = 0
        for ci in range(min(int(n_cars), 60)):
            bl = _cs(ci, acsys.CS.BestLap)
            if bl and bl > 0:
                if best_overall == 0 or bl < best_overall:
                    best_overall = bl
        dados["best_overall_ms"] = best_overall

        # gap ao carro à frente e atrás (spline normalizada 0-1)
        my_spline = dados.get("spline") or 0.0
        ref_lap   = dados.get("best_lap_ms") or best_overall
        lap_s     = (ref_lap / 1000.0) if ref_lap and ref_lap > 0 else 90.0
        gap_ahead_s  = 0.0
        gap_behind_s = 0.0
        if n_cars > 1 and my_spline is not None:
            min_ahead  = None
            min_behind = None
            for ci in range(1, min(int(n_cars), 60)):
                sp = _cs(ci, acsys.CS.NormalizedSplinePosition)
                if sp is None:
                    continue
                diff_fwd = (sp - my_spline) % 1.0
                if 0.001 < diff_fwd < 0.5:
                    if min_ahead is None or diff_fwd < min_ahead:
                        min_ahead = diff_fwd
                elif diff_fwd >= 0.5:
                    diff_bk = 1.0 - diff_fwd
                    if min_behind is None or diff_bk < min_behind:
                        min_behind = diff_bk
            if min_ahead  is not None:
                gap_ahead_s  = round(min_ahead  * lap_s, 1)
            if min_behind is not None:
                gap_behind_s = round(min_behind * lap_s, 1)
        dados["gap_ahead_s"]  = gap_ahead_s
        dados["gap_behind_s"] = gap_behind_s

        mensagem = json.dumps(dados).encode("utf-8")
        udp_socket.sendto(mensagem, (RECEIVER_IP, RECEIVER_PORT))
    except Exception as e:
        with open(DEBUG_FILE, "a") as f:
            f.write("acUpdate ERRO: {}\n".format(e))


def acShutdown():
    global udp_socket, sm_reader
    if sm_reader:
        sm_reader.close()
    with open(DEBUG_FILE, "a") as f:
        f.write("acShutdown — total updates: {}\n".format(update_count))
    if udp_socket:
        udp_socket.close()
        udp_socket = None
