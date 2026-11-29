"""Odometri penceresi: kırpma genişliği ve siyah köşe maskesi (yol haritası 1.3a).

Odometri 300 m'lik kuzey-yukarı kırpmada çalışıyor. Kare atlanınca (ya da kamera
yavaşlayınca) adım büyüyor, ardışık kırpmaların örtüşmesi azalıyor ve odometri
tutmuyor (Faz 22: her 2. karede %95 → %50). Burada yalnızca odometri ölçülür,
süzgeç yok: adım tutma oranı ve gerçek adıma göre hata (m), 7 uçuş, uçuş başına
ilk 300 kare, her kare ve her 2. kare.

    python scripts/43_odometri_pencere.py
Çıktı: results/43_odometri_pencere.json
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from src import paths  # noqa: E402
from src import pipeline as P  # noqa: E402
from src.flight import load_flight  # noqa: E402
from src.geo import SatelliteMap  # noqa: E402
from src.odometry import VisualOdometry  # noqa: E402
from src.preprocess import drone_to_northup  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FLIGHTS = ["01", "03", "04", "05", "06", "09", "11"]
N, OUT_PX = 300, 640
AYARLAR = [("300 m", 300.0, False), ("300 m + maske", 300.0, True),
           ("600 m + maske", 600.0, True)]


def valid_mask(img_shape, yaw, gsd, sat_gsd, size_m):
    """Döndürülmüş karenin geçerli bölgesi, kenardan 6 px içeride."""
    ones = np.full(img_shape[:2], 255, np.uint8)
    m = drone_to_northup(ones, yaw, gsd, sat_gsd, size_m, yaw_sign=-1.0, out_px=OUT_PX)
    return cv2.erode((m > 250).astype(np.uint8) * 255, np.ones((13, 13), np.uint8))


def main():
    out = {}
    for fid in FLIGHTS:
        flight = load_flight(str(paths.FULL), fid)
        sat = SatelliteMap(flight.satellite_path)
        gsd = P.estimate_drone_gsd(flight)
        d = flight.df
        n = min(N, flight.n_frames)
        frames = {}
        for i in range(n):
            im = cv2.imread(str(flight.image_path(i)), cv2.IMREAD_GRAYSCALE)
            yaw = float(d["Phi1"].iloc[i])
            for name, size_m, use_mask in AYARLAR:
                g = drone_to_northup(im, yaw, gsd, sat.gsd, size_m, yaw_sign=-1.0, out_px=OUT_PX)
                mk = valid_mask(im.shape, yaw, gsd, sat.gsd, size_m) if use_mask else None
                frames.setdefault(name, []).append((g, mk))
        gt_n, gt_e = d["north_m"].values[:n], d["east_m"].values[:n]
        out[fid] = {}
        for name, size_m, _ in AYARLAR:
            for stride in (1, 2):
                vo = VisualOdometry(m_per_px=size_m / OUT_PX)
                idx = np.arange(0, n, stride)
                ok, errs = [], []
                for a, b in zip(idx[:-1], idx[1:]):
                    (ga, ma), (gb, mb) = frames[name][a], frames[name][b]
                    s = vo.step(ga, gb, ma, mb)
                    ok.append(s.ok)
                    if s.ok:
                        errs.append(np.hypot(s.d_north_m - (gt_n[b] - gt_n[a]),
                                             s.d_east_m - (gt_e[b] - gt_e[a])))
                r = {"tutma": float(np.mean(ok)),
                     "medyan_adim_hatasi_m": float(np.median(errs)) if errs else float("nan"),
                     "p90_adim_hatasi_m": float(np.percentile(errs, 90)) if errs else float("nan")}
                out[fid][f"{name} / adim {stride}"] = r
                print(f"{fid}  {name:15s} adım {stride}: tutma %{r['tutma']*100:5.1f}  "
                      f"adım hatası medyan {r['medyan_adim_hatasi_m']:6.1f}  "
                      f"%90 {r['p90_adim_hatasi_m']:6.1f} m", flush=True)
        sat.close()
    (ROOT / "results" / "43_odometri_pencere.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nÖZET (7 uçuş ortalaması)")
    for name, _, _ in AYARLAR:
        for stride in (1, 2):
            k = f"{name} / adim {stride}"
            t = np.mean([out[f][k]["tutma"] for f in FLIGHTS])
            e = np.median([out[f][k]["medyan_adim_hatasi_m"] for f in FLIGHTS])
            print(f"  {k:24s} tutma %{t*100:5.1f}  adım hatası (uçuş medyanlarının medyanı) {e:5.1f} m")


if __name__ == "__main__":
    main()
