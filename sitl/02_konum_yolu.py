"""2.2: GeoAnchor konumu otopilota hangi yoldan verilmeli?

İki yol, aynı görevde (01 ile aynı kare, 120 m, 600 m kenar), simüle GPS hiç yok:
  gps_input  GPS_INPUT mesajı, GPS1_TYPE=14 (MAVLink GPS); EKF onu GPS sanır.
  vision     VISION_POSITION_ESTIMATE + VISION_SPEED_ESTIMATE, VISO_TYPE=1,
             EK3_SRC1_POSXY/VELXY=6; yerel NED, köken SET_GPS_GLOBAL_ORIGIN ile.
Konum = SITL'in gerçek konumu + gecikme + Gauss gürültü (GeoAnchor'ın canlı yolu
2 Hz, ~0,1-0,2 s gecikme, medyan hata ~7-15 m). Hız gürültüsüz (odometri yerine).

Ölçülen: EKF kabul etti mi (arm), görev bitti mi, EKF konum hatası (gerçek
konuma göre, uçuş boyunca medyan / p95), iniş noktasının eve uzaklığı.
SITL gerçek zamanlı (speedup 1) çalışır; kaynak duvar saatiyle zamanlanıyor.

    python sitl/02_konum_yolu.py --yol gps_input --sigma 10
Çıktı: results/sitl_02_<yol>_s<sigma>.json
"""
import sys
import json
import time
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np  # noqa: E402
from pymavlink import mavutil  # noqa: E402

from sitl.ortak import Sitl, KonumKaynagi, offset_latlon, dist_m  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOME = (32.3046267, 119.8968847, 0.0, 321.0)
ALT, KENAR = 120.0, 600.0

PARAMS = {
    "gps_input": {"GPS1_TYPE": 14, "GPS1_DELAY_MS": 200, "SIM_GPS1_ENABLE": 0,
                  "EK3_CHECK_SCALE": 500},   # varsayılan 100: hAcc > ~5 m GPS reddedilir
    "vision": {"GPS1_TYPE": 0, "SIM_GPS1_ENABLE": 0, "VISO_TYPE": 1, "VISO_DELAY_MS": 200,
               "EK3_SRC1_POSXY": 6, "EK3_SRC1_VELXY": 6, "EK3_SRC1_POSZ": 1,
               "EK3_SRC1_VELZ": 0, "EK3_SRC1_YAW": 1},
}


def run(yol, sigma, ek=None, etiket=None):
    prm = dict(PARAMS[yol])
    if yol == "vision":
        prm["VISO_POS_M_NSE"] = max(sigma, 0.5)
    prm.update(ek or {})
    s = Sitl(HOME, speedup=1, params=prm)
    src = None
    out = {"yol": yol, "sigma_m": sigma, "parametre": prm}
    msgs = []
    try:
        src = KonumKaynagi(yol, gecikme_s=0.2, sigma_m=sigma, origin=HOME[:2])
        if yol == "vision":          # köken onaylanana kadar (ilk gönderimler EKF hazır olmadan düşüyor)
            t0, ok = time.time(), None
            while time.time() - t0 < 60 and ok is None:
                s.m.mav.set_gps_global_origin_send(s.m.target_system, int(HOME[0] * 1e7),
                                                   int(HOME[1] * 1e7), 0, int(time.time() * 1e6))
                ok = s.recv("GPS_GLOBAL_ORIGIN", 1)
            out["koken_onay"] = ok is not None
        try:
            out["ekf_hazir_sn"] = s.wait_ekf_ok(timeout=90)
        except RuntimeError:
            out["ekf_hazir_sn"] = None
        if yol == "vision":
            s.command(mavutil.mavlink.MAV_CMD_DO_SET_HOME, 0, 0, 0, 0, HOME[0], HOME[1], 0)
        wps = [offset_latlon(HOME[0], HOME[1], n, e) + (ALT,)
               for n, e in [(KENAR, 0), (KENAR, KENAR), (0, KENAR), (0, 0)]]
        s.upload_mission(wps)
        try:
            s.arm_takeoff(ALT, timeout=180)
            out["arm"] = True
        except RuntimeError as e:
            out["arm"], out["hata"] = False, str(e)
            s.drain(3, lambda m: msgs.append(m.text) if m.get_type() == "STATUSTEXT" else None)
        reached, err, truth, landed = set(), [], None, False
        last = None
        if out["arm"]:
            s.mode("AUTO")
            t0 = time.time()
            while time.time() - t0 < 900:
                msg = s.recv(["MISSION_ITEM_REACHED", "GLOBAL_POSITION_INT", "SIMSTATE",
                              "HEARTBEAT", "STATUSTEXT"], 2)
                if msg is None:
                    continue
                t = msg.get_type()
                if t == "SIMSTATE":
                    truth = (msg.lat / 1e7, msg.lng / 1e7)
                elif t == "GLOBAL_POSITION_INT" and truth is not None:
                    last = (msg.lat / 1e7, msg.lon / 1e7)
                    err.append(dist_m(truth[0], truth[1], *last))
                elif t == "MISSION_ITEM_REACHED":
                    reached.add(msg.seq)
                    print(f"  görev noktası {msg.seq}", flush=True)
                elif t == "STATUSTEXT":
                    msgs.append(msg.text)
                elif t == "HEARTBEAT" and len(reached) >= len(wps) and \
                        not msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED:
                    landed = True
                    break
        e = np.array(err) if err else np.array([np.nan])
        out.update({
            "ulasilan": sorted(reached), "gorev_noktasi": len(wps), "indi_ve_disarm": landed,
            "ekf_hata_medyan_m": float(np.median(e)), "ekf_hata_p95_m": float(np.percentile(e, 95)),
            "ekf_hata_max_m": float(np.max(e)),
            "inis_eve_uzaklik_m": float(dist_m(HOME[0], HOME[1], *truth)) if truth else None,
            "basarili": bool(landed and len(reached) >= len(wps)),
            "statustext": msgs[-15:]})
    finally:
        if src is not None:
            src.close()
        s.close()
    print(json.dumps({k: v for k, v in out.items() if k not in ("statustext", "parametre")},
                     ensure_ascii=False))
    name = etiket or f"sitl_02_{yol}_s{sigma:g}"
    (ROOT / "results" / f"{name}.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--yol", choices=list(PARAMS), required=True)
    ap.add_argument("--sigma", type=float, default=10.0)
    a = ap.parse_args()
    run(a.yol, a.sigma)
