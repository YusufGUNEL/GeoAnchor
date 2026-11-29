"""Gerçek zamanlı oynatma: kareler sabit hızda gelir, eşleme ayrı iş parçacığında (yol haritası 1.4).

Kare i, başlangıçtan i/hz saniye sonra "kameradan düşer". Ana iş parçacığı onu
okur, kuzeye çevirir, SIFT odometrisini hesaplar ve canlı süzgeçten konumu
yayınlar. Eşleme (DINOv2 + LoFTR + parçacık süzgeci) ayrı iş parçacığında, kendi
hızında, eldeki en yeni kare üzerinde çalışır (src/realtime.py).

Veri kümesinde kareler ~7 sn arayla (medyan 95 m) çekilmiş. 2 Hz oynatma zamanı
~14 kat sıkıştırır: hareket aynı, eşlemeye ayrılan süre 14 kat az. Bu,
eşleştiricinin yetişemediği en kötü durumu ölçer.

Ölçülen:
  gecikme  : karenin düştüğü an -> konumun yayınlandığı an (odometri yolu)
  hata     : yayınlanan konum ile o karenin gerçek konumu arasındaki mesafe
  eşleme   : kaç kare eşlendi, eşleme sonucu kareye göre kaç ms geç geldi

    python scripts/41_gercek_zaman.py --hz 2
    python scripts/41_gercek_zaman.py --sync       # taban: her kare eşlemeyi bekler
Çıktı: results/41_gercek_zaman_<etiket>.json. Güç modu Dengeli/Performans olmalı.
"""
import sys
import time
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

from src import paths  # noqa: E402
from src.flight import load_flight  # noqa: E402
from src.geo import SatelliteMap  # noqa: E402
from src.geometry import AttitudeModel  # noqa: E402
from src.matching import LoFTRMatcher, make_matcher  # noqa: E402
from src.localize import SingleFrameLocalizer  # noqa: E402
from src.particle_filter import PFConfig  # noqa: E402
from src.sequential import SequentialLocalizer  # noqa: E402
from src.preprocess import drone_to_northup  # noqa: E402
from src.odometry import VisualOdometry  # noqa: E402
from src.features import Dinov2Embedder  # noqa: E402
from src.realtime import AsyncLocalizer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CACHE = paths.CACHE
ATT = AttitudeModel(pitch_bias_deg=2.006, roll_bias_deg=-0.137)  # 07 ile aynı
DRONE_GSD, TILE_M, OUT_PX = 0.1142, 300.0, 640                     # 03a ile aynı
STAGES = ["bekleme", "oku", "kuzey", "odometri", "yayin"]          # bekleme: geç kalınan süre


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hz", type=float, default=2.0)
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--matcher", default="loftr")
    a = ap.parse_args()
    tag = ("sync" if a.sync else f"{a.hz:g}hz") + ("" if a.matcher == "loftr" else "_" + a.matcher)

    flight = load_flight(str(paths.RAW), "03")
    sat = SatelliteMap(flight.satellite_path)
    g = np.load(CACHE / "tilegrid_03.npz")
    te = np.load(CACHE / "tile_emb_448.npy")
    loc = SingleFrameLocalizer(sat, g["lat"], g["lon"], te,
                               LoFTRMatcher(size=640) if a.matcher == "loftr" else make_matcher(a.matcher), ATT)
    d = flight.df
    seq = SequentialLocalizer(sat, loc, ATT, float(d["lat"].iloc[0]), float(d["lon"].iloc[0]),
                              pf_cfg=PFConfig(n_particles=600), use_online_yaw=True, seed=0)
    vo = VisualOdometry(m_per_px=TILE_M / OUT_PX)
    emb = Dinov2Embedder(img_size=448, mode="both")
    _ = emb.embed(np.zeros((1, OUT_PX, OUT_PX, 3), np.uint8), batch=1)   # CUDA ısınması
    torch.cuda.synchronize()
    al = AsyncLocalizer(seq, embed_fn=lambda rgb: emb.embed(rgb[None], batch=1)[0], sync=a.sync)

    n = flight.n_frames if a.max_frames is None else min(a.max_frames, flight.n_frames)
    lat = np.zeros(n)
    T = {k: np.zeros(n) for k in STAGES}       # ana iş parçacığı, adım adım
    arrive = np.zeros(n)
    err = np.full(n, np.nan)
    gt_n, gt_e = d["north_m"].values, d["east_m"].values

    prev = None
    t0 = time.perf_counter() + 0.5
    for i in range(n):
        r = d.iloc[i]
        arrive[i] = t0 + (0.0 if a.sync else i / a.hz)
        now = time.perf_counter()
        if a.sync:
            arrive[i] = now
        elif arrive[i] > now:
            time.sleep(arrive[i] - now)
        ta = time.perf_counter()
        im = cv2.imread(str(flight.image_path(i)))
        tb = time.perf_counter()
        nu = drone_to_northup(im, float(r.Phi1), DRONE_GSD, sat.gsd, TILE_M,
                              yaw_sign=-1.0, out_px=OUT_PX)
        gray = cv2.cvtColor(nu, cv2.COLOR_BGR2GRAY)
        tc = time.perf_counter()
        # 40_profil ile aynı odometri ve duruş düzeltmesi
        fwd, rgt = ATT.offset_body(np.array([r.Kappa]), np.array([r.Omega]),
                                   np.array([r.height]))
        yaw = np.radians(float(r.Phi1))
        off = (float(fwd[0] * np.cos(yaw) - rgt[0] * np.sin(yaw)),
               float(fwd[0] * np.sin(yaw) + rgt[0] * np.cos(yaw)))
        dn = de = None
        if prev is not None:
            s = vo.step(prev, gray)
            if s.ok:
                dn = s.d_north_m - (off[0] - prev_off[0])
                de = s.d_east_m - (off[1] - prev_off[1])
        prev, prev_off = gray, off
        td = time.perf_counter()
        rgb = cv2.cvtColor(nu, cv2.COLOR_BGR2RGB)
        pn, pe, _ = al.push(i, gray, rgb, float(r.Kappa), float(r.Omega), float(r.height),
                            float(r.Phi1), dn, de)
        te_ = time.perf_counter()
        lat[i] = (te_ - arrive[i]) * 1000
        for k_, dt in zip(STAGES, (ta - arrive[i], tb - ta, tc - tb, td - tc, te_ - td)):
            T[k_][i] = dt * 1000
        if np.isfinite(pn):
            err[i] = float(np.hypot(pn - gt_n[i], pe - gt_e[i]))
        if (i + 1) % 50 == 0:
            print(f"  {i+1}/{n}  medyan hata {np.nanmedian(err[:i+1]):.1f} m  "
                  f"gecikme p95 {np.percentile(lat[:i+1], 95):.0f} ms  "
                  f"eşlenen {len(al.results)}", flush=True)
    al.close()

    mk = np.array(sorted(al.results))
    meas_delay = np.array([(al.done_at[k] - arrive[k]) * 1000 for k in mk])
    n_loftr = np.array([al.results[k].n_loftr for k in mk])

    def st(x):
        return {"medyan": float(np.median(x)), "ort": float(x.mean()),
                "p95": float(np.percentile(x, 95)), "max": float(x.max())}

    e = err[np.isfinite(err)]
    out = {
        "ucus": "03", "n": int(n), "mod": tag, "hz": None if a.sync else a.hz,
        "gpu": torch.cuda.get_device_name(0),
        "gecikme_ms": st(lat),
        "asama_ms": {k: st(T[k]) for k in STAGES},
        "eslenen_kare": int(len(mk)), "eslenen_oran": float(len(mk) / n),
        "esleme_gecikmesi_ms": st(meas_delay),
        "loftr_cagri_eslenen_kare_basina": float(n_loftr.mean()),
        "kapsama": float(len(e) / n), "medyan_hata_m": float(np.median(e)),
        "p90_hata_m": float(np.percentile(e, 90)), "max_hata_m": float(e.max()),
    }
    print(f"\n=== GERÇEK ZAMANLI OYNATMA (uçuş 03, {n} kare, {tag}) ===")
    v = out["gecikme_ms"]
    print(f"  konum gecikmesi   medyan {v['medyan']:.0f}  p95 {v['p95']:.0f}  max {v['max']:.0f} ms")
    for k_ in STAGES:
        v = out["asama_ms"][k_]
        print(f"    {k_:9s} medyan {v['medyan']:5.0f}  p95 {v['p95']:5.0f} ms")
    v = out["esleme_gecikmesi_ms"]
    print(f"  eşlenen kare      {len(mk)}/{n} (%{out['eslenen_oran']*100:.0f}), "
          f"sonuç gecikmesi medyan {v['medyan']:.0f}  p95 {v['p95']:.0f} ms")
    print(f"  kapsama %{out['kapsama']*100:.1f}, medyan hata {out['medyan_hata_m']:.2f} m, "
          f"%90 {out['p90_hata_m']:.2f} m, en büyük {out['max_hata_m']:.1f} m")

    np.savez(ROOT / "results" / f"41_gercek_zaman_{tag}.npz", err=err, lat=lat, measured=mk,
             meas_delay=meas_delay, n_loftr=n_loftr,
             modes=np.array([al.results[k].mode for k in mk]))
    p = ROOT / "results" / f"41_gercek_zaman_{tag}.json"
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{p.name} yazıldı")
    sat.close()


if __name__ == "__main__":
    main()
