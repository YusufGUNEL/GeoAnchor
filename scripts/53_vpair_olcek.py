r"""Faz 38 - VPAIR'de IHA olcegi yerden yukseklikle orantili mi?

Gercek konumda sorgu ile uydu kesiti arasindaki benzerlik donusumunun olcek
bileseni olculuyor (300 esit aralikli kare, LoFTR, >=60 ic nokta). Sorgu
onbellegi sabit olcekle hazirlandiysa ve gercek olcek yukseklikle orantiliysa
log(olcek) ile log(h / medyan h) arasindaki egim +1 olur; kare basina olcekli
onbellekte (20_multiflight.py --kare-olcek) 0'a inmeli.

    python scripts/53_vpair_olcek.py --veri D:\GeoAnchorData\vpair\ucus
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np

from src import paths
from src.flight import load_flight
from src.geo import SatelliteMap
from src.matching import LoFTRMatcher


def olc(q, f, sat, m, idx, r):
    s_, r_ = [], []
    for i in idx:
        rr = f.df.iloc[i]
        crop, _, _, _ = sat.crop_meters(float(rr.lat), float(rr.lon), 400.0, 640)
        pa, pb, _ = m.match(cv2.cvtColor(np.ascontiguousarray(q[i]), cv2.COLOR_RGB2GRAY),
                            cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY))
        if len(pa) < 30:
            continue
        M, k = cv2.estimateAffinePartial2D(pa.astype(np.float32), pb.astype(np.float32),
                                           method=cv2.RANSAC, ransacReprojThreshold=4.0)
        if M is None or k.sum() < 60:
            continue
        s_.append(np.hypot(M[0, 0], M[1, 0]))
        r_.append(r[i])
    s_, r_ = np.log(s_), np.log(r_)
    return len(s_), float(np.polyfit(r_, s_, 1)[0]), float(np.corrcoef(r_, s_)[0, 1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--veri", required=True)
    ap.add_argument("--ucus", default="vp")
    a = ap.parse_args()
    f = load_flight(a.veri, a.ucus)
    sat = SatelliteMap(f.satellite_path)
    m = LoFTRMatcher(size=640)
    h = f.df["height"].values.astype(float)
    r = h / np.median(h)
    idx = np.linspace(0, f.n_frames - 1, 300).astype(int)
    for ad in (a.ucus, a.ucus + "_ko"):
        p = paths.CACHE_MULTI / f"northup_{ad}_640.npy"
        if not p.exists():
            print("%s yok, atlandi" % p.name)
            continue
        n, egim, rho = olc(np.load(p, mmap_mode="r"), f, sat, m, idx, r)
        print("%-24s n=%d  egim %.2f  korelasyon %.2f" % (p.name, n, egim, rho))
    sat.close()


if __name__ == "__main__":
    main()
