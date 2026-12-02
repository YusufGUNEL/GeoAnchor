"""Aşama 3b — VPAIR için taban harita (resmi ortofoto, WMS'ten).

VPAIR'in kendi "reference_views" görüntüleri her sorgu karesi için o karenin
gerçek konumunda üretilmiş render'lar; harita olarak kullanmak konumu sızdırır.
Onun yerine eyaletlerin açık ortofotosu çekilir:

  NRW  DOP (wms_nw_dop, nw_dop_rgb)   Datenlizenz Deutschland – Zero 2.0
  RLP  DOP20 (rp_dop20)               Datenlizenz Deutschland – Namensnennung 2.0
       ©GeoBasis-DE / LVermGeoRP (2026), dl-de/by-2-0, http://www.lvermgeo.rlp.de
       [Daten bearbeitet]

Uçuşun güneyi Rheinland-Pfalz'a giriyor: önce NRW istenir, NRW'nin saydam
(kapsamadığı) pikselleri RLP'den doldurulur.

Harita yörüngenin çevresindeki bir koridordur (varsayılan ±2 km): görev
planlayıcısı rotayı bilir, uçuş 08'deki gibi haritalar da uçuşu saran bir
alandır. Koridor dışı siyah kalır. Çıktı EPSG:4326 GeoTIFF (SatelliteMap'in
beklediği düzen), 0,5 m/piksel; sorgu kareleri zaten ~0,5 m/piksel.

Kullanım: python scripts/50_vpair_harita.py [--koridor 2000] [--gsd 0.5]
"""
import argparse
import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pandas as pd
import rasterio
import requests
from PIL import Image
from rasterio.transform import from_origin
from rasterio.windows import Window

from src import paths
from src.geo import latlon_to_local_m, meters_per_degree

VPAIR = paths.DATA_ROOT / "vpair"
NRW = ("https://www.wms.nrw.de/geobasis/wms_nw_dop", "nw_dop_rgb")
RLP = ("https://geo4.service24.rlp.de/wms/rp_dop20.fcgi", "rp_dop20")
BLOK = 2048


def wms(kaynak, bbox, w, h, oturum):
    url, katman = kaynak
    prm = {"SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap",
           "LAYERS": katman, "STYLES": "", "SRS": "EPSG:4326",
           "BBOX": ",".join("%.9f" % v for v in bbox), "WIDTH": w, "HEIGHT": h,
           "FORMAT": "image/png", "TRANSPARENT": "TRUE"}
    for deneme in range(6):
        try:
            r = oturum.get(url, params=prm, timeout=120)
            if r.ok and r.headers.get("content-type", "").startswith("image"):
                return np.asarray(Image.open(io.BytesIO(r.content)).convert("RGBA"))
        except requests.RequestException:
            pass
        time.sleep(5 * (deneme + 1))
    raise RuntimeError("WMS yanit vermedi: %s %s" % (katman, bbox))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--koridor", type=float, default=2000.0, help="m, yorungeye en fazla uzaklik")
    ap.add_argument("--gsd", type=float, default=0.5, help="m/piksel")
    ap.add_argument("--paralel", type=int, default=6, help="paralel istek")
    a = ap.parse_args()

    d = pd.read_csv(VPAIR / "full" / "poses.csv")
    lat_c = float(d.lat.mean())
    m_lat, m_lon = meters_per_degree(lat_c)
    dlat, dlon = a.gsd / m_lat, a.gsd / m_lon          # derece / piksel
    pay = a.koridor / m_lat + 1e-3
    top, bot = d.lat.max() + pay, d.lat.min() - pay
    left, right = d.lon.min() - a.koridor / m_lon - 1e-3, d.lon.max() + a.koridor / m_lon + 1e-3
    nbx = int(np.ceil((right - left) / dlon / BLOK))
    nby = int(np.ceil((top - bot) / dlat / BLOK))
    W, H = nbx * BLOK, nby * BLOK

    # koridora değen bloklar: blok merkezinin yörüngeye uzaklığı < koridor + yarım köşegen
    yn, ye = latlon_to_local_m(d.lat.values, d.lon.values, lat_c, left)
    yarim = BLOK * a.gsd / np.sqrt(2)
    bloklar = []
    for by in range(nby):
        for bx in range(nbx):
            clat = top - (by + 0.5) * BLOK * dlat
            clon = left + (bx + 0.5) * BLOK * dlon
            cn, ce = latlon_to_local_m(np.array([clat]), np.array([clon]), lat_c, left)
            if np.min(np.hypot(yn - cn[0], ye - ce[0])) < a.koridor + yarim:
                bloklar.append((bx, by))
    print("harita %d x %d px (%.1f x %.1f km), %d/%d blok koridorda"
          % (W, H, W * a.gsd / 1000, H * a.gsd / 1000, len(bloklar), nbx * nby), flush=True)

    out = VPAIR / "ucus" / "vp" / "satellitevp.tif"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.tif")
    prof = dict(driver="GTiff", width=W, height=H, count=3, dtype="uint8",
                crs="EPSG:4326", transform=from_origin(left, top, dlon, dlat),
                tiled=True, blockxsize=512, blockysize=512, compress="JPEG",
                photometric="YCBCR", jpeg_quality=92, BIGTIFF="YES")
    oturum = requests.Session()
    oturum.headers["User-Agent"] = "geoanchor-research/1.0"
    sayac = {"nrw": 0, "rlp": 0, "bos": 0}

    def getir(b):
        bx, by = b
        bb = (left + bx * BLOK * dlon, top - (by + 1) * BLOK * dlat,
              left + (bx + 1) * BLOK * dlon, top - by * BLOK * dlat)
        im = wms(NRW, bb, BLOK, BLOK, oturum)
        rgb, al = im[..., :3].copy(), im[..., 3]
        if (al < 255).any():
            im2 = wms(RLP, bb, BLOK, BLOK, oturum)
            m = (al < 255) & (im2[..., 3] == 255)
            rgb[m] = im2[..., :3][m]
            sayac["rlp"] += 1
            if not m.any() and (al == 0).all():
                sayac["bos"] += 1
        else:
            sayac["nrw"] += 1
        return bx, by, rgb

    t0 = time.time()
    with rasterio.open(tmp, "w", **prof) as ds, ThreadPoolExecutor(a.paralel) as ex:
        for k, (bx, by, rgb) in enumerate(ex.map(getir, bloklar)):
            ds.write(np.moveaxis(rgb, 2, 0),
                     window=Window(bx * BLOK, by * BLOK, BLOK, BLOK))
            if (k + 1) % 20 == 0:
                print("  %d/%d blok (%.1f dk) %s" % (k + 1, len(bloklar),
                      (time.time() - t0) / 60, sayac), flush=True)
    tmp.replace(out)
    print("bitti: %s (%.1f dk) %s" % (out, (time.time() - t0) / 60, sayac))


if __name__ == "__main__":
    main()
