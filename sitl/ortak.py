"""ArduPilot SITL yardımcıları (yol haritası Aşama 2).

SITL, ArduPilot'un Windows için derlenmiş ArduCopter'ı (Mission Planner'ın
kullandığı yapı; https://firmware.ardupilot.org/Tools/MissionPlanner/sitl/CopterStable/).
Program depoda değil: varsayılan konum $GEOANCHOR_DATA/sitl/copter. Kurulum:
README'deki "Simulation" adımları.

Her deneme temiz başlar: eeprom.bin silinir, SITL alt süreç olarak açılır,
pymavlink ile SERIAL0 (tcp:5760) üzerinden konuşulur.
"""
from __future__ import annotations

import math
import shutil
import subprocess
import time
from pathlib import Path

from pymavlink import mavutil

from src import paths

SITL_DIR = paths.DATA_ROOT / "sitl" / "copter"
MODES = {"STABILIZE": 0, "GUIDED": 4, "AUTO": 3, "LOITER": 5, "RTL": 6, "LAND": 9}


class Sitl:
    def __init__(self, home: tuple[float, float, float, float], speedup: float = 1.0,
                 log: Path | None = None, instance: int = 0, params: dict | None = None):
        """params: açılışta yüklenecek ek parametreler (yeniden başlatma gerektirenler dahil)."""
        self.home = home
        # Her kopya kendi klasöründe: eeprom.bin, ek.parm ve logs/ paylaşılırsa paralel koşular
        # birbirinin dosyasını ezer. Kopya 0 eski yerde kalır.
        d = SITL_DIR if instance == 0 else SITL_DIR / f"i{instance}"
        if instance:
            d.mkdir(exist_ok=True)
            shutil.copy(SITL_DIR / "copter.parm", d)
        (d / "eeprom.bin").unlink(missing_ok=True)
        defaults = "copter.parm"
        if params:
            (d / "ek.parm").write_text(
                "".join(f"{k} {v}" + chr(10) for k, v in params.items()), encoding="ascii")
            defaults += ",ek.parm"
        self.logf = open(log or (SITL_DIR.parent / f"sitl_log{instance or ''}.txt"), "w")
        h = ",".join(str(x) for x in home)
        self.proc = subprocess.Popen(
            [str(SITL_DIR / "ArduCopter.exe"), "--model", "+", "--speedup", str(speedup),
             "--home", h, "--defaults", defaults, f"-I{instance}"],
            cwd=d, stdout=self.logf, stderr=subprocess.STDOUT)
        self.m = mavutil.mavlink_connection(f"tcp:127.0.0.1:{5760 + 10 * instance}",
                                            retries=30, source_system=255)
        self.m.wait_heartbeat(timeout=60)
        self.m.mav.request_data_stream_send(self.m.target_system, self.m.target_component,
                                            mavutil.mavlink.MAV_DATA_STREAM_ALL, 10, 1)

    # --- temel ---
    def close(self):
        try:
            self.m.close()
        finally:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.logf.close()

    def recv(self, types, timeout=5.0):
        return self.m.recv_match(type=types, blocking=True, timeout=timeout)

    def drain(self, dur: float, on_msg=None):
        """dur saniye mesajları okur; on_msg(msg) her mesajda çağrılır."""
        t0 = time.time()
        while time.time() - t0 < dur:
            msg = self.m.recv_match(blocking=True, timeout=0.05)
            if msg is not None and on_msg is not None:
                on_msg(msg)

    def set_param(self, name: str, value: float, tries: int = 5):
        for _ in range(tries):
            self.m.mav.param_set_send(self.m.target_system, self.m.target_component,
                                      name.encode(), float(value),
                                      mavutil.mavlink.MAV_PARAM_TYPE_REAL32)
            r = self.m.recv_match(type="PARAM_VALUE", blocking=True, timeout=3)
            while r is not None and r.param_id != name:
                r = self.m.recv_match(type="PARAM_VALUE", blocking=True, timeout=3)
            if r is not None and abs(r.param_value - value) < 1e-4:
                return
        raise RuntimeError(f"parametre ayarlanamadı: {name}={value}")

    def reboot(self):
        self.m.mav.command_long_send(self.m.target_system, self.m.target_component,
                                     mavutil.mavlink.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN,
                                     0, 1, 0, 0, 0, 0, 0, 0)
        time.sleep(3)
        self.m.wait_heartbeat(timeout=60)
        self.m.mav.request_data_stream_send(self.m.target_system, self.m.target_component,
                                            mavutil.mavlink.MAV_DATA_STREAM_ALL, 10, 1)

    def mode(self, name: str):
        self.m.mav.set_mode_send(self.m.target_system,
                                 mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, MODES[name])
        t0 = time.time()
        while time.time() - t0 < 10:
            hb = self.recv("HEARTBEAT", 1)
            if hb is not None and hb.custom_mode == MODES[name]:
                return
        raise RuntimeError(f"mod değişmedi: {name}")

    def command(self, cmd, *p, timeout=5.0):
        p = list(p) + [0] * (7 - len(p))
        self.m.mav.command_long_send(self.m.target_system, self.m.target_component, cmd, 0, *p)
        r = self.m.recv_match(type="COMMAND_ACK", blocking=True, timeout=timeout)
        return None if r is None else r.result

    def wait_ekf_ok(self, timeout=120, need_abs=True):
        """EKF yatay konum (mutlak) bayrağı gelene kadar bekler."""
        flag = mavutil.mavlink.EKF_POS_HORIZ_ABS if need_abs else mavutil.mavlink.EKF_POS_HORIZ_REL
        t0 = time.time()
        while time.time() - t0 < timeout:
            r = self.recv("EKF_STATUS_REPORT", 2)
            if r is not None and r.flags & flag and not r.flags & mavutil.mavlink.EKF_UNINITIALIZED:
                return time.time() - t0
        raise RuntimeError("EKF hazır olmadı")

    def arm_takeoff(self, alt: float, timeout=120):
        self.mode("GUIDED")
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.command(mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 1) == 0:
                break
            time.sleep(2)
        else:
            raise RuntimeError("arm edilemedi")
        t_cmd = 0.0
        while time.time() - t0 < timeout:
            if time.time() - t_cmd > 10:          # tırmanış başlamadıysa komutu yinele
                self.command(mavutil.mavlink.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, alt)
                t_cmd = time.time()
            r = self.recv("GLOBAL_POSITION_INT", 2)
            if r is not None:
                if r.relative_alt / 1000 > 2:
                    t_cmd = float("inf")
                if r.relative_alt / 1000 > alt * 0.95:
                    return
        raise RuntimeError("kalkış irtifasına ulaşılmadı")

    def upload_mission(self, wps: list[tuple[float, float, float]]):
        """wps: (lat, lon, göreli irtifa). Sıra 0 ev, sonra waypoint'ler, en sonda RTL (eve dön + in)."""
        M = mavutil.mavlink
        items = [(M.MAV_CMD_NAV_WAYPOINT, *self.home[:2], 0)]
        items += [(M.MAV_CMD_NAV_WAYPOINT, la, lo, al) for la, lo, al in wps]
        items.append((M.MAV_CMD_NAV_RETURN_TO_LAUNCH, 0, 0, 0))
        self.m.mav.mission_count_send(self.m.target_system, self.m.target_component, len(items))
        for _ in range(len(items)):
            req = self.recv(["MISSION_REQUEST_INT", "MISSION_REQUEST"], 5)
            if req is None:
                raise RuntimeError("görev yüklenemedi")
            c, la, lo, al = items[req.seq]
            self.m.mav.mission_item_int_send(
                self.m.target_system, self.m.target_component, req.seq,
                M.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, c, 0, 1, 0, 0, 0, 0,
                int(la * 1e7), int(lo * 1e7), al)
        ack = self.recv("MISSION_ACK", 5)
        if ack is None or ack.type != 0:
            raise RuntimeError(f"görev kabul edilmedi: {ack}")


def offset_latlon(lat, lon, d_north, d_east):
    """Yerel kuzey/doğu metre ofsetini enlem/boylama çevirir (küçük mesafeler)."""
    return (lat + d_north / 111_320.0,
            lon + d_east / (111_320.0 * math.cos(math.radians(lat))))


def dist_m(lat1, lon1, lat2, lon2):
    dn = (lat2 - lat1) * 111_320.0
    de = (lon2 - lon1) * 111_320.0 * math.cos(math.radians(lat1))
    return math.hypot(dn, de)


GPS_EPOCH = 315964800          # 1980-01-06, Unix zamanı
LEAP = 18


class KonumKaynagi:
    """GPS'in yerine geçen konum: SITL'in gerçek konumu + gecikme + gürültü (+ isteğe bağlı kesinti).

    Ayrı bir MAVLink bağlantısında (SERIAL1, tcp:5762) kendi iş parçacığında
    çalışır; ana bağlantı görev komutlarıyla meşgulken de akış sürer.

    yol: "gps_input" (GPS_INPUT, GPS1_TYPE=14) ya da "vision"
         (VISION_POSITION_ESTIMATE + VISION_SPEED_ESTIMATE, yerel NED).
    sabit_ofset: (kuzey, doğu) m, gerçek konuma eklenen sabit kaydırma.
    hata_fn(t, yol_m) -> (dn, de, sigma_m, kesinti_mi[, fix_type]): verilirse Gauss
         gürültünün yerine geçer; t kaynak açıldığından beri saniye, yol_m uçulan yatay
         yol. fix_type (varsayılan 3) GPS_INPUT'a olduğu gibi gider; 0 = "konum yok".
    gps_id: GPS_INPUT'un hangi GPS örneğine gittiği (0 = GPS1, 1 = GPS2).

    hz gönderim hızı, olcum_hz GeoAnchor ölçüm hızı: gürültü örneği olcum_hz'de
    yenilenir, aradaki gönderimlerde aynı hata taşınır (köprü son ölçümü hızla
    ileri iter). ArduPilot GPS güncellemeleri arası ortalama 215 ms altında değilse "not healthy" sayıyor (AP_GPS::is_healthy); 2 Hz doğrudan
    gönderim kabul edilmiyor (results/sitl_02_gps_input_s10_2hz.json).
    """

    def __init__(self, yol: str, hz: float = 10.0, gecikme_s: float = 0.2,
                 sigma_m: float = 0.0, sabit_ofset=(0.0, 0.0), origin=None,
                 hata_fn=None, seed: int = 0, instance: int = 0, olcum_hz: float = 2.0,
                 gps_id: int = 0, uydu: int = 12, hiz_gonder: bool = True,
                 hiz_oran: float = 0.0, hiz_tau: float = 20.0, hiz_hata_fn=None,
                 durgun_v: float = 0.0):
        import threading
        import numpy as np
        self.np = np
        self.rng = np.random.default_rng(seed)
        self.yol, self.hz, self.gecikme = yol, hz, gecikme_s
        self.sigma, self.ofset, self.origin = sigma_m, sabit_ofset, origin
        self.hata_fn, self.gps_id, self.uydu = hata_fn, gps_id, uydu
        self.yol_m = 0.0
        self.hiz_gonder = hiz_gonder     # False: GPS_INPUT'ta yatay hız yok sayılır, EKF yalnız konum görür
        # hiz_oran > 0: hıza 1σ = max(0,5 m/s, oran·|v|) gürültü (odometri hızı), zamanla ilişkili
        self.hiz_oran, self.hiz_tau = hiz_oran, hiz_tau
        self._hiz_hata = (0.0, 0.0, 0.0)
        # hiz_hata_fn(t, yol_m) -> (evn, eve, sigma) m/s: ölçülmüş odometri hız hatası;
        # verilirse AR(1) modelinin yerine geçer, evn NaN = odometri yok (yatay hız gönderilmez)
        self.hiz_hata_fn = hiz_hata_fn
        # durgun_v > 0: hız hatası min(1, |v|/durgun_v) ile ölçeklenir. Duran kamera aynı kareyi
        # görür, odometri ~0 verir; yol_m'ye bağlı hata modeli ise yerde sabit kalıp EKF'ye sahte
        # kayma gösteriyor, iniş algılayıcısı büyük açı isteği yüzünden disarm etmiyordu (Faz 32).
        self.durgun_v = durgun_v
        self.olcum_hz = olcum_hz
        self._hata = (0.0, 0.0, 0.0, False)       # (dn, de, sigma, kesinti)
        self._sonraki_olcum = 0.0
        self.m = mavutil.mavlink_connection(f"tcp:127.0.0.1:{5762 + 10 * instance}",
                                            retries=30, source_system=254)
        self.m.wait_heartbeat(timeout=30)
        self.m.mav.request_data_stream_send(self.m.target_system, self.m.target_component,
                                            mavutil.mavlink.MAV_DATA_STREAM_ALL, 20, 1)
        self.hist = []                 # (t, lat, lon, alt_msl)
        # Simülasyon saati / duvar saati (SYSTEM_TIME.time_boot_ms, ~5 sn pencere). Çok kopya
        # paralelken SITL gerçek zamanın gerisinde kalıyor (16 kopyada ~0,8); hız duvar saatiyle
        # bölünürse o oranda düşük çıkıyor ve EKF'ye sahte hız hatası gidiyor (Faz 33).
        self._saat = []                # (duvar, sim) sn
        self.sim_oran = 1.0
        self.sim_oran_min = 1.0
        self.alt = self.rel_alt = self.vz = 0.0
        self.gonderilen = []           # (t, lat, lon, sigma, kesinti)
        self._stop = False
        self.t0 = time.time()
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()

    def close(self):
        self._stop = True
        self.th.join(5)
        self.m.close()

    def _truth_at(self, t):
        h = [x for x in self.hist if x[0] <= t]
        return h[-1] if h else None

    def _loop(self):
        nxt = time.time()
        while not self._stop:
            msg = self.m.recv_match(blocking=True, timeout=0.02)
            now = time.time()
            if msg is not None:
                ty = msg.get_type()
                if ty == "SIMSTATE":
                    if self.hist:
                        self.yol_m += dist_m(self.hist[-1][1], self.hist[-1][2],
                                             msg.lat / 1e7, msg.lng / 1e7)
                    self.hist.append((now, msg.lat / 1e7, msg.lng / 1e7))
                    self.hist = self.hist[-400:]
                elif ty == "SYSTEM_TIME":
                    self._saat.append((now, msg.time_boot_ms / 1000.0))
                    while self._saat[-1][0] - self._saat[0][0] > 5.0:
                        self._saat.pop(0)
                    dw = self._saat[-1][0] - self._saat[0][0]
                    if dw > 3.0:
                        self.sim_oran = (self._saat[-1][1] - self._saat[0][1]) / dw
                        self.sim_oran_min = min(self.sim_oran_min, self.sim_oran)
                elif ty == "GLOBAL_POSITION_INT":
                    self.alt = msg.alt / 1000.0
                    self.rel_alt, self.vz = msg.relative_alt / 1000.0, msg.vz / 100.0
            if now >= nxt and self.hist:
                nxt = now + 1.0 / self.hz
                self._send(now)

    def _send(self, now):
        np = self.np
        ora = max(self.sim_oran, 0.05)
        a = self._truth_at(now - self.gecikme / ora)      # gecikme simülasyon saatinde
        b = self._truth_at(now - (self.gecikme + 0.5) / ora)
        if a is None:
            return
        if now >= self._sonraki_olcum:
            self._sonraki_olcum = now + 1.0 / self.olcum_hz
            if self.hata_fn is not None:
                self._hata = self.hata_fn(now - self.t0, self.yol_m)
            else:
                sig = self.sigma
                self._hata = (self.rng.normal(0, sig / np.sqrt(2)),
                              self.rng.normal(0, sig / np.sqrt(2)), sig, False)
            if self.hiz_hata_fn is not None:
                self._hiz_hata = self.hiz_hata_fn(now - self.t0, self.yol_m)
            elif self.hiz_oran > 0 and b is not None and a[0] > b[0]:
                v = dist_m(b[1], b[2], a[1], a[2]) / ((a[0] - b[0]) * ora)
                sv = max(0.5, self.hiz_oran * v)
                # AR(1), τ = hiz_tau sn: odometri hız hatası yavaş değişir (ölçek, yön sapması);
                # her ölçümde bağımsız gürültü IMU ile çelişen sahte ivme üretiyor ve EKF'yi
                # yönelim sıfırlamasına itiyor (results/sitl_03_03_hizbeyaz.json)
                r = math.exp(-1.0 / (self.olcum_hz * self.hiz_tau))
                q = sv * math.sqrt(1 - r * r)
                self._hiz_hata = (r * self._hiz_hata[0] + self.rng.normal(0, q),
                                  r * self._hiz_hata[1] + self.rng.normal(0, q), sv)
        hn, he, sig, kesinti = self._hata[:4]
        fix = self._hata[4] if len(self._hata) > 4 else 3
        if kesinti:
            self.gonderilen.append((now, float("nan"), float("nan"), sig, True))
            return
        dn, de = self.ofset[0] + hn, self.ofset[1] + he
        lat, lon = offset_latlon(a[1], a[2], dn, de)
        vn = ve = 0.0
        if b is not None and a[0] > b[0]:
            dt = (a[0] - b[0]) * ora                      # simülasyon saniyesi
            vn = (a[1] - b[1]) * 111_320.0 / dt
            ve = (a[2] - b[2]) * 111_320.0 * math.cos(math.radians(a[1])) / dt
        hiz_yok = not math.isfinite(self._hiz_hata[0])
        if not hiz_yok:
            k = min(1.0, math.hypot(vn, ve) / self.durgun_v) if self.durgun_v > 0 else 1.0
            vn, ve = vn + k * self._hiz_hata[0], ve + k * self._hiz_hata[1]
        self.gonderilen.append((now, lat, lon, sig, False))
        M = mavutil.mavlink
        if self.yol == "gps_input":
            gps_s = now - GPS_EPOCH + LEAP
            week, tow_ms = int(gps_s // 604800), int((gps_s % 604800) * 1000)
            hacc = max(sig, 0.5)
            ign = M.GPS_INPUT_IGNORE_FLAG_VEL_VERT
            if not self.hiz_gonder or hiz_yok:
                ign |= M.GPS_INPUT_IGNORE_FLAG_VEL_HORIZ
            self.m.mav.gps_input_send(
                int(now * 1e6), self.gps_id, ign,
                tow_ms, week, fix, int(lat * 1e7), int(lon * 1e7), self.alt,
                1.0, 1.0, vn, ve, 0.0, max(0.5, self._hiz_hata[2]), hacc, 2.0, self.uydu)
        else:
            on, oe = self.origin
            x = (lat - on) * 111_320.0
            y = (lon - oe) * 111_320.0 * math.cos(math.radians(on))
            var = max(sig, 0.5) ** 2
            cov = [0.0] * 21
            cov[0], cov[6], cov[11] = var, var, 4.0
            self.m.mav.vision_position_estimate_send(int(now * 1e6), x, y, -self.rel_alt,
                                                     0, 0, 0, cov, 0)
            self.m.mav.vision_speed_estimate_send(int(now * 1e6), vn, ve, self.vz,
                                                  [1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0], 0)
