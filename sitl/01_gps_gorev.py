"""2.1b: SITL'de GPS ile kalkış -> görev -> eve dönüş -> iniş çalışıyor mu?

Uçuş 03'ün başlangıç noktasında, 120 m irtifada 600 m kenarlı kare görev.
Başarı: bütün görev noktalarına ulaşıldı, araç evin 5 m yakınında indi ve
motorlarını kapattı.

    python sitl/01_gps_gorev.py
Çıktı: results/sitl_01_gps_gorev.json
"""
import sys
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from pymavlink import mavutil  # noqa: E402

from sitl.ortak import Sitl, offset_latlon, dist_m  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOME = (32.3046267, 119.8968847, 0.0, 321.0)      # uçuş 03'ün ilk karesi
ALT, KENAR, HIZLANMA = 120.0, 600.0, 5.0


def main():
    s = Sitl(HOME, speedup=HIZLANMA)
    try:
        t_ekf = s.wait_ekf_ok()
        print(f"EKF hazır ({t_ekf:.0f} sn duvar saati)", flush=True)
        wps = [offset_latlon(HOME[0], HOME[1], n, e) + (ALT,)
               for n, e in [(KENAR, 0), (KENAR, KENAR), (0, KENAR), (0, 0)]]
        s.upload_mission(wps)
        s.arm_takeoff(ALT)
        s.mode("AUTO")
        reached, track = set(), []
        t0 = time.time()
        landed = False
        while time.time() - t0 < 600:
            msg = s.recv(["MISSION_ITEM_REACHED", "GLOBAL_POSITION_INT", "HEARTBEAT"], 2)
            if msg is None:
                continue
            t = msg.get_type()
            if t == "MISSION_ITEM_REACHED":
                reached.add(msg.seq)
                print(f"  görev noktası {msg.seq} ulaşıldı", flush=True)
            elif t == "GLOBAL_POSITION_INT":
                track.append((msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000))
            elif t == "HEARTBEAT" and len(reached) >= len(wps) and \
                    not msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED:
                landed = True
                break
        la, lo, al = track[-1]
        d_home = dist_m(HOME[0], HOME[1], la, lo)
        out = {"gorev_noktasi": len(wps), "ulasilan": sorted(reached), "indi_ve_disarm": landed,
               "eve_uzaklik_m": d_home, "son_irtifa_m": al,
               "basarili": landed and d_home < 5 and len(reached) >= len(wps)}
        print(json.dumps(out, ensure_ascii=False))
        (ROOT / "results" / "sitl_01_gps_gorev.json").write_text(
            json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    finally:
        s.close()


if __name__ == "__main__":
    main()
