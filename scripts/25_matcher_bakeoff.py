"""Esleyici kiyaslamasi: LoFTR vs RoMa.

Cok ucuslu degerlendirme sunu gosterdi: basarimi belirleyen sey esleme
kalitesi. Ucus 08'de gercek konumda BILE medyan 8 ic nokta cikiyor, ucus 03'te
544. Yani darboğaz suzgec veya fuzyon degil, ESLEYICI.

Bu betik iki esleyiciyi ayni karelerde, gercek konumda karsilastirir. Konum
aramasi devrede degil — dogru yere bakiliyor. Fark varsa dogrudan esleyiciden
gelir.

Olculenler: ic nokta sayisi, esleme tutma orani, konum hatasi, sure, VRAM.

Yol haritasi 1.5 icin genisletildi (hizli esleyiciler: XFeat, LightGlue-SP,
LightGlue-DISK). Ek olcu "yanlis tutma": ayni kare, gercek konumdan
YANLIS_M uzaktaki bir uydu kirpmasiyla eslenir; >= 40 ic nokta cikarsa esleyici
olmayan bir yeri "buldum" demistir. Suzgecin kotu konuma kilitlenmesi buradan
gelir. Dogru yerde tutup hatasi > 50 m olan eslesmeler de ayrica sayilir.

    python scripts/25_matcher_bakeoff.py --matchers "loftr xfeat lg-superpoint lg-disk" --tag hizli
"""
import sys
import json
import time
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import cv2
import numpy as np
import torch

from src import paths
from src.flight import load_flight
from src.geo import SatelliteMap, haversine_m
from src.matching import make_matcher
from src import pipeline as P

DATA = str(paths.FULL)
CACHE = paths.CACHE_MULTI
ROOT = Path(__file__).resolve().parents[1]
CROP_M, OUT_PX = 400.0, 640


class RomaMatcher:
    """RoMa sarmalayici — LoFTRMatcher ile ayni arayuz.

    RoMa yogun bir eslesme alani uretir; guven esigine gore orneklem alinir.
    4 GB'lik kartta calisabilmek icin kaba/ince cozunurluk dusuk tutuluyor.
    """

    def __init__(self, coarse=280, upsample=448, n_sample=5000, device="cuda"):
        from romatch import roma_outdoor
        self.model = roma_outdoor(device=device, coarse_res=coarse,
                                  upsample_res=upsample)
        self.model.upsample_preds = False
        self.n_sample = n_sample
        self.device = device
        self.size = upsample

    @torch.no_grad()
    def match(self, img_a: np.ndarray, img_b: np.ndarray):
        from PIL import Image
        ha, wa = img_a.shape[:2]
        hb, wb = img_b.shape[:2]
        pa_img = Image.fromarray(cv2.cvtColor(img_a, cv2.COLOR_GRAY2RGB)
                                 if img_a.ndim == 2 else img_a)
        pb_img = Image.fromarray(cv2.cvtColor(img_b, cv2.COLOR_GRAY2RGB)
                                 if img_b.ndim == 2 else img_b)
        warp, cert = self.model.match(pa_img, pb_img, device=self.device)
        matches, c = self.model.sample(warp, cert, num=self.n_sample)
        kpa, kpb = self.model.to_pixel_coordinates(matches, ha, wa, hb, wb)
        return (kpa.cpu().numpy(), kpb.cpu().numpy(),
                c.cpu().numpy() if hasattr(c, "cpu") else np.asarray(c))


YANLIS_M = 800.0     # yanlis kirpmanin gercek konuma uzakligi (kirpma 400 m, ortusme yok)
TUT = 40             # tutma esigi (ic nokta), eski kiyaslamayla ayni


def northup(fid: str):
    """Ucusun kuzey-yukari onbellegi; yoksa 20_multiflight ile ayni yoldan uretilir."""
    p = CACHE / f"northup_{fid}_640.npy"
    if p.exists():
        return np.load(p, mmap_mode="r")
    flight = load_flight(DATA, fid)
    sat = SatelliteMap(flight.satellite_path)
    q = P.cache_northup(flight, sat, P.estimate_drone_gsd(flight), CACHE)
    sat.close()
    return q


def _inliers(pa, pb):
    if len(pa) < 30:
        return 0, None
    H, mask = cv2.findHomography(pa.astype(np.float32), pb.astype(np.float32),
                                 cv2.USAC_MAGSAC, 4.0, maxIters=10_000,
                                 confidence=0.999)
    if H is None or mask is None:
        return 0, None
    return int(mask.sum()), H


def evaluate(fid: str, matcher, name: str, n: int = 24) -> dict:
    flight = load_flight(DATA, fid)
    sat = SatelliteMap(flight.satellite_path)
    q = northup(fid)
    idxs = np.linspace(0, flight.n_frames - 1, n).astype(int)
    rng = np.random.default_rng(0)
    inl, errs, t_all, wrong_inl = [], [], [], []
    torch.cuda.reset_peak_memory_stats()
    for i in idxs:
        r = flight.df.iloc[i]
        lat, lon = float(r.lat), float(r.lon)
        if not sat.contains(lat, lon):
            continue
        crop_rgb, x0, y0, _ = sat.crop_meters(lat, lon, CROP_M, OUT_PX)
        qg = cv2.cvtColor(np.ascontiguousarray(q[i]), cv2.COLOR_RGB2GRAY)
        cg = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2GRAY)
        torch.cuda.synchronize()
        t0 = time.perf_counter()
        pa, pb, _ = matcher.match(qg, cg)
        torch.cuda.synchronize()
        t_all.append(time.perf_counter() - t0)
        k, H = _inliers(pa, pb)
        inl.append(k)
        if k >= TUT:
            p = H @ np.array([OUT_PX / 2, OUT_PX / 2, 1.0])
            if abs(p[2]) > 1e-9:
                u, v = p[0] / p[2], p[1] / p[2]
                mx, my = sat.out_px_to_map_px(u, v, x0, y0, CROP_M, OUT_PX)
                la, lo = sat.px_to_latlon(mx, my)
                errs.append(haversine_m(lat, lon, float(la), float(lo)))
        # yanlis yer: haritanin icinde kalan rastgele bir yon
        for _ in range(8):
            a = rng.uniform(0, 2 * np.pi)
            dlat = YANLIS_M * np.cos(a) / 111_320.0
            dlon = YANLIS_M * np.sin(a) / (111_320.0 * np.cos(np.radians(lat)))
            if sat.contains(lat + dlat, lon + dlon):
                wc, _, _, _ = sat.crop_meters(lat + dlat, lon + dlon, CROP_M, OUT_PX)
                wa, wb, _ = matcher.match(qg, cv2.cvtColor(wc, cv2.COLOR_RGB2GRAY))
                wrong_inl.append(_inliers(wa, wb)[0])
                break
    sat.close()
    inl, errs, w = np.array(inl), np.array(errs), np.array(wrong_inl)
    return {"esleyici": name, "ucus": fid,
            "medyan_ic_nokta": float(np.median(inl)),
            "ort_ic_nokta": float(inl.mean()),
            "tutma_orani": float((inl >= TUT).mean()),
            "medyan_hata_m": float(np.median(errs)) if len(errs) else float("nan"),
            "n_konum": int(len(errs)),
            "dogru_yerde_kotu_oran": float((errs > 50).mean()) if len(errs) else float("nan"),
            "yanlis_yerde_tutma_orani": float((w >= TUT).mean()) if len(w) else float("nan"),
            "yanlis_yerde_medyan_ic_nokta": float(np.median(w)) if len(w) else float("nan"),
            "yanlis_yerde_max_ic_nokta": int(w.max()) if len(w) else 0,
            "n_yanlis": int(len(w)),
            "ms_medyan": float(np.median(t_all) * 1000),
            "ms": float(np.mean(t_all) * 1000),
            "vram_mb": float(torch.cuda.max_memory_allocated() / 1e6)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flights", default="03 01 05 02 08 10")
    ap.add_argument("--matchers", default="loftr roma")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    fl = a.flights.split()
    out_p = ROOT / "results" / ("25_matcher_bakeoff%s.json" % ("_" + a.tag if a.tag else ""))

    for fid in fl:              # onbellekler once, sure olcumune karismasin
        northup(fid)

    out = []
    for name in a.matchers.split():
        print("\n=== %s ===" % name, flush=True)
        try:
            m = RomaMatcher() if name == "roma" else make_matcher(name)
            # isinma: ilk cagrida CUDA cekirdekleri derleniyor
            z = np.zeros((OUT_PX, OUT_PX), np.uint8)
            z[::7, :] = 255
            m.match(z, z)
        except Exception as ex:
            print("  %s yuklenemedi: %s" % (name, str(ex)[:200]), flush=True)
            continue
        for fid in fl:
            try:
                r = evaluate(fid, m, name)
            except Exception as ex:
                print("  ucus %s BASARISIZ: %s" % (fid, str(ex)[:160]), flush=True)
                torch.cuda.empty_cache()
                continue
            out.append(r)
            print("  ucus %s: ic nokta %5.0f | tutma %%%3.0f | hata %7.2f m | yanlis "
                  "yerde tutma %%%3.0f (max %4d) | %4.0f ms | VRAM %4.0f MB" % (
                      fid, r["medyan_ic_nokta"], r["tutma_orani"] * 100,
                      r["medyan_hata_m"], r["yanlis_yerde_tutma_orani"] * 100,
                      r["yanlis_yerde_max_ic_nokta"], r["ms_medyan"], r["vram_mb"]),
                  flush=True)
            out_p.write_text(json.dumps(out, indent=2, ensure_ascii=False),
                             encoding="utf-8")
        del m
        torch.cuda.empty_cache()
    print("\nyazildi:", out_p)


if __name__ == "__main__":
    main()
