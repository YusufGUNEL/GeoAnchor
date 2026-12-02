"""Aşama 3b — VPAIR'i UAV-VisLoc uçuş klasörü düzenine çevirir.

Böylece load_flight ve 20_multiflight.py hiç değişmeden VPAIR'de koşar:

  <vpair>/ucus/vp/vp.csv           num, filename, date, lat, lon, height, Omega, Kappa, Phi1
  <vpair>/ucus/vp/drone/           -> <vpair>/full/queries (dizin bağlantısı)
  <vpair>/ucus/vp/satellitevp.tif  50_vpair_harita.py üretir

Dönüşümler (poses.csv: lat, lon, altitude [m], roll, pitch, yaw [rad]):
  height = altitude - Copernicus GLO-30 yüzey yüksekliği => yerden yükseklik (AGL)
           altitude deniz seviyesine göre (EGM, DEM ile aynı referans): örnek
           kümenin ECEF'i 47,7 m geoit verse de, altitude'tan geoiti çıkarınca
           beklenen ölçek 0,349 m/px, ardışık karelerden ölçülen 0,415 m/px;
           çıkarmayınca 0,412 m/px. Duruş eğimi de aynı 1,18 oranını veriyordu.
           UAV-VisLoc'ta height deniz seviyesine göre ve ölçek kalibrasyonla
           bulunuyor; burada AGL vermek bilgiyi daha doğru kullanmak demek.
  Phi1   = degrees(yaw) + --yon-ofset   (yaw = kuzeyden saat yönüne burun yönü;
           görüntünün "yukarı"sı ile burun arasındaki açı deneyle bulunur)
  Kappa  = --egim-isaret * degrees(pitch)   (hattın ileri eğim kanalı)
  Omega  = --yalpa-isaret * degrees(roll)   (hattın yana yatma kanalı)
  date   = 1970'ten itibaren kare başına 1 sn (VPAIR'de zaman damgası yok;
           hat zamanı kullanmıyor)

Kullanım: python scripts/51_vpair_ucus.py --yon-ofset 0 --egim-isaret 1 --yalpa-isaret 1
  (deneyle: LoFTR ile 30 düz karede ofset 0 tek başına eşleşiyor, 22/30;
   274 karede ileri = +1,19 h·tan(pitch), sağ = -1,18 h·tan(roll))
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pandas as pd
import rasterio

from src import paths

VPAIR = paths.DATA_ROOT / "vpair"


def zemin(lat, lon):
    g = np.full(len(lat), np.nan)
    for p in sorted((VPAIR / "dem").glob("Copernicus_DSM_*.tif")):
        with rasterio.open(p) as ds:
            b = ds.bounds
            m = (lon >= b.left) & (lon < b.right) & (lat > b.bottom) & (lat <= b.top)
            if m.any():
                g[m] = [v[0] for v in ds.sample(zip(lon[m], lat[m]))]
    if np.isnan(g).any():
        raise SystemExit("DEM eksik: %d karede zemin yok" % np.isnan(g).sum())
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yon-ofset", type=float, required=True, help="derece")
    ap.add_argument("--egim-isaret", type=float, required=True)
    ap.add_argument("--yalpa-isaret", type=float, required=True)
    a = ap.parse_args()

    p = pd.read_csv(VPAIR / "full" / "poses.csv")
    agl = p.altitude.values - zemin(p.lat.values, p.lon.values)
    d = pd.DataFrame({
        "num": np.arange(1, len(p) + 1),
        "filename": p.filename,
        "date": pd.Timestamp(0) + pd.to_timedelta(np.arange(len(p)), unit="s"),
        "lat": p.lat, "lon": p.lon, "height": agl,
        "Omega": a.yalpa_isaret * np.degrees(p.roll),
        "Kappa": a.egim_isaret * np.degrees(p.pitch),
        "Phi1": (np.degrees(p.yaw) + a.yon_ofset + 180) % 360 - 180,
    })
    out = VPAIR / "ucus" / "vp"
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "vp.csv", index=False)
    drone = out / "drone"
    if not drone.exists():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(drone),
                        str(VPAIR / "full" / "queries")], check=True)
    print("%d kare yazildi: %s | AGL medyan %.0f m (%.0f-%.0f)"
          % (len(d), out / "vp.csv", np.median(agl), agl.min(), agl.max()))


if __name__ == "__main__":
    main()
