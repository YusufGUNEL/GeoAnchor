"""Uçuş öncesi uygunluk: eşleme oranı yalnızca harita ve rotadan tahmin edilebilir mi? (yol haritası 3.1)

Mevcut "eşleme oranı" gerçek İHA kareleriyle ölçülüyor; uçuştan önce o kareler
yok. Burada tahminciler YALNIZCA uydu haritasından, rota üzerindeki her noktada
400 m'lik kırpmadan hesaplanır: doku (Sobel enerjisi, Laplace varyansı, kenar
yoğunluğu, köşe sayısı, entropi), düz alan oranı, bitki örtüsü oranı (ExG).

Hedef (yalnızca değerlendirme için, gerçek karelerden): kare gerçek konumdaki
uydu kırpmasıyla XFeat+LighterGlue ile eşlenir, >= 40 iç nokta "eşlenebilir".
Rota 25 karelik kesimlere bölünür; kesim başına ölçülen oran ile haritadan
tahmin edilen oran karşılaştırılır. Tahmin modeli: standartlaştırılmış
öznitelikler üzerinde ridge regresyon, bir uçuş dışarıda bırakılarak.

    python scripts/44_uygunluk.py
Çıktı: results/44_uygunluk.json, figures/44_uygunluk.png
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from src import paths  # noqa: E402
from src.flight import load_flight  # noqa: E402
from src.geo import SatelliteMap  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FLIGHTS = ["01", "02", "03", "04", "05", "06", "08", "09", "10", "11"]
CROP_M, OUT_PX, TUT, SEG = 400.0, 640, 40, 25
OZ = ["sobel", "laplace", "kenar", "kose", "entropi", "duz_oran", "bitki_oran"]


def map_features(rgb: np.ndarray) -> list[float]:
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1)
    sob = float(np.mean(np.hypot(gx, gy)))
    lap = float(cv2.Laplacian(g, cv2.CV_32F).var())
    edge = float((cv2.Canny(g, 60, 150) > 0).mean())
    kose = float(len(cv2.FastFeatureDetector_create(threshold=25).detect(g)))
    h = np.bincount(g.ravel(), minlength=256).astype(float)
    h /= h.sum()
    ent = float(-(h[h > 0] * np.log2(h[h > 0])).sum())
    b = g[: OUT_PX // 16 * 16, : OUT_PX // 16 * 16].reshape(OUT_PX // 16, 16, OUT_PX // 16, 16)
    duz = float((b.std(axis=(1, 3)) < 6).mean())
    r, gg, bb = (rgb[..., k].astype(float) for k in range(3))
    exg = 2 * gg - r - bb
    bitki = float((exg > 20).mean())
    return [sob, lap, edge, kose, ent, duz, bitki]


def per_flight(fid, matcher):
    p = ROOT / "results" / f"44_uygunluk_{fid}.npz"
    if p.exists():
        z = np.load(p)
        return z["X"], z["inl"]
    flight = load_flight(str(paths.FULL), fid)
    sat = SatelliteMap(flight.satellite_path)
    q = np.load(paths.CACHE_MULTI / f"northup_{fid}_640.npy", mmap_mode="r")
    d = flight.df
    X = np.full((flight.n_frames, len(OZ)), np.nan)
    inl = np.full(flight.n_frames, -1)
    for i in range(flight.n_frames):
        lat, lon = float(d["lat"].iloc[i]), float(d["lon"].iloc[i])
        if not sat.contains(lat, lon):
            continue
        crop, _, _, _ = sat.crop_meters(lat, lon, CROP_M, OUT_PX)
        X[i] = map_features(crop)
        qg = cv2.cvtColor(np.ascontiguousarray(q[i]), cv2.COLOR_RGB2GRAY)
        pa, pb, _ = matcher.match(qg, cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY))
        k = 0
        if len(pa) >= 30:
            H, m = cv2.findHomography(pa, pb, cv2.USAC_MAGSAC, 4.0, maxIters=10_000,
                                      confidence=0.999)
            k = int(m.sum()) if H is not None and m is not None else 0
        inl[i] = k
    sat.close()
    np.savez(p, X=X, inl=inl)
    return X, inl


def rank(x):
    r = np.empty(len(x))
    r[np.argsort(x, kind="stable")] = np.arange(len(x))
    return r


def spearman(a, b):
    return float(np.corrcoef(rank(a), rank(b))[0, 1])


def ridge(X, y, lam=1.0):
    A = np.c_[X, np.ones(len(X))]
    I_ = np.eye(A.shape[1])
    I_[-1, -1] = 0
    return np.linalg.solve(A.T @ A + lam * I_, A.T @ y)


def main():
    from src.matching import make_matcher
    m = make_matcher("xfeat-lg")
    seg = {}                     # uçuş -> (öznitelik ortalamaları, ölçülen oran)
    for fid in FLIGHTS:
        X, inl = per_flight(fid, m)
        ok = (inl >= 0) & np.isfinite(X).all(1)
        Xs, ys = [], []
        idx = np.where(ok)[0]
        for s in range(0, len(idx) - SEG + 1, SEG):
            j = idx[s:s + SEG]
            Xs.append(X[j].mean(0))
            ys.append(float((inl[j] >= TUT).mean()))
        seg[fid] = (np.array(Xs), np.array(ys))
        print(f"uçuş {fid}: {len(ys)} kesim, ölçülen eşlenebilir oran %{np.mean(inl[ok] >= TUT)*100:.0f}",
              flush=True)

    allX = np.concatenate([seg[f][0] for f in FLIGHTS])
    ally = np.concatenate([seg[f][1] for f in FLIGHTS])
    out = {"kesim_kare": SEG, "n_kesim": int(len(ally)), "tek_oznitelik_spearman": {}}
    print("\ntek öznitelik, kesim bazında Spearman ρ (10 uçuş birlikte):")
    for k, name in enumerate(OZ):
        rho = spearman(allX[:, k], ally)
        out["tek_oznitelik_spearman"][name] = rho
        print(f"  {name:11s} {rho:+.2f}")

    # bir uçuş dışarıda: ridge, standartlaştırma eğitim uçuşlarından
    pred = {}
    for f in FLIGHTS:
        tr = [g for g in FLIGHTS if g != f]
        Xtr = np.concatenate([seg[g][0] for g in tr])
        ytr = np.concatenate([seg[g][1] for g in tr])
        Xl = np.log1p(np.abs(Xtr)) * np.sign(Xtr)
        mu, sd = Xl.mean(0), Xl.std(0) + 1e-9
        w = ridge((Xl - mu) / sd, ytr)
        Xt = np.log1p(np.abs(seg[f][0])) * np.sign(seg[f][0])
        pred[f] = np.clip(np.c_[(Xt - mu) / sd, np.ones(len(Xt))] @ w, 0, 1)
    P = np.concatenate([pred[f] for f in FLIGHTS])
    rho = spearman(P, ally)
    out["lofo_spearman"] = rho
    out["ucuslar"] = {f: {"olculen": float(seg[f][1].mean()), "tahmin": float(pred[f].mean()),
                          "ucus_ici_spearman": spearman(pred[f], seg[f][1]) if len(pred[f]) > 2 else None}
                      for f in FLIGHTS}
    print(f"\nLOFO ridge, kesim bazında Spearman ρ = {rho:.2f}  (hedef ≥ 0,60)")
    print("uçuş | ölçülen | tahmin | uçuş içi ρ")
    for f in FLIGHTS:
        u = out["ucuslar"][f]
        r_ = u["ucus_ici_spearman"]
        print(f"  {f} |  %{u['olculen']*100:4.0f}  |  %{u['tahmin']*100:4.0f} | "
              f"{'—' if r_ is None else f'{r_:+.2f}'}")
    # ürün sorusu: "riskli" (tahmin < 0,5) dediği kesimler gerçekten kötü mü?
    for esik in (0.4, 0.5):
        risk, kotu = P < esik, ally < 0.5
        out[f"riskli_{esik}"] = {
            "isaretlenen_kesim": int(risk.sum()),
            "isabet": float(kotu[risk].mean()) if risk.any() else float("nan"),
            "yakalama": float(risk[kotu].mean()) if kotu.any() else float("nan")}
        r_ = out[f"riskli_{esik}"]
        print(f"riskli (tahmin < {esik}): {r_['isaretlenen_kesim']} kesim, "
              f"%{r_['isabet']*100:.0f}'i gerçekten kötü (ölçülen < 0,5); "
              f"kötü kesimlerin %{r_['yakalama']*100:.0f}'ini yakalıyor")
    fr = spearman(np.array([out["ucuslar"][f]["tahmin"] for f in FLIGHTS]),
                  np.array([out["ucuslar"][f]["olculen"] for f in FLIGHTS]))
    out["ucus_bazinda_spearman"] = fr
    print(f"uçuş bazında ρ = {fr:.2f}")
    (ROOT / "results" / "44_uygunluk.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    for f in FLIGHTS:
        ax.scatter(pred[f], seg[f][1], s=12, alpha=0.6,
                   label=f, marker="x" if f in ("02", "08", "10") else "o")
    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_xlabel("haritadan tahmin edilen eşlenebilir oran (LOFO)")
    ax.set_ylabel("ölçülen eşlenebilir oran")
    ax.set_title(f"25 karelik kesimler, Spearman ρ = {rho:.2f}")
    ax.legend(fontsize=7, ncol=2, title="uçuş (x: başarısız)", title_fontsize=7)
    fig.tight_layout()
    fig.savefig(ROOT / "figures" / "44_uygunluk.png", dpi=130)
    print("yazıldı: results/44_uygunluk.json, figures/44_uygunluk.png")


if __name__ == "__main__":
    main()
