"""VPAIR'de ucus zorlugu yasasi tutuyor mu?

21_why_flights_differ.py UAV-VisLoc'un 10 ucusunda "gercek konumda medyan ic
nokta" ile nihai medyan hata arasinda log-log bir egilim buldu. Burada ayni
olcum (ayni 30 ornek, LoFTR 640, 400 m kesit) VPAIR ucusunda yapiliyor ve
UAV-VisLoc egilimi bu ucus icin hangi hatayi ongoruyorsa, olculen hatayla
karsilastiriliyor. Egilim yalniz UAV-VisLoc noktalarindan kuruluyor; VPAIR
noktasi egilime katilmiyor (disaridan sinama).

Ek olarak ucus ICINDE: 300 karede (her 9. kare) gercek konumda ic nokta ve o
karedeki konum hatasi; dusuk ic noktali bolgelerde (orman) hata buyuyor mu.

    python scripts/52_vpair_zorluk.py --veri D:\\GeoAnchorData\\vpair\\ucus
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np

from src.matching import LoFTRMatcher

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "why", ROOT / "scripts" / "21_why_flights_differ.py")
why = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(why)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--veri", required=True)
    ap.add_argument("--ucus", default="vp")
    ap.add_argument("--ic-ornek", type=int, default=300,
                    help="ucus ici karsilastirma icin ornek kare sayisi")
    a = ap.parse_args()

    why.DATA = a.veri
    matcher = LoFTRMatcher(size=640)

    # 1) ucuslar arasi: UAV-VisLoc egilimi VPAIR'i ongoruyor mu
    ref = json.loads((ROOT / "results" / "21_flight_difficulty.json")
                     .read_text(encoding="utf-8"))
    x = np.array([v["medyan_ic_nokta"] for v in ref.values()])
    y = np.array([v["medyan_hata_m"] for v in ref.values()])
    lx, ly = np.log10(np.maximum(x, 1)), np.log10(y)
    k = np.polyfit(lx, ly, 1)
    rho = float(np.corrcoef(lx, ly)[0, 1])
    res = np.std(ly - np.polyval(k, lx), ddof=2)

    m = why.measure(a.ucus, matcher)
    out = {"ucus": a.ucus, "olcum": m,
           "egilim": {"egim": float(k[0]), "kesisim": float(k[1]),
                      "log_log_korelasyon": rho,
                      "artik_std_log10": float(res),
                      "n_ucus": int(len(x))}}
    tahmin = float(10 ** np.polyval(k, np.log10(max(m["medyan_ic_nokta"], 1))))
    out["tahmin_medyan_m"] = tahmin
    out["tahmin_aralik_1sigma_m"] = [tahmin / 10 ** res, tahmin * 10 ** res]
    for e in ("loftr", "xfeatlg"):
        p = ROOT / "results" / f"20_multiflight_vpair_{e}.json"
        if p.exists():
            r = json.loads(p.read_text(encoding="utf-8"))[a.ucus]
            out[f"olculen_medyan_m_{e}"] = r["medyan_m"]
    print("VPAIR: medyan ic nokta %.0f, tutma %%%.0f, medyan eslesme %.0f"
          % (m["medyan_ic_nokta"], m["tutma_orani"] * 100, m["medyan_eslesme"]))
    print("UAV-VisLoc egilimi (%d ucus, rho %.2f): tahmin %.1f m (1 sigma %.1f-%.1f)"
          % (len(x), rho, tahmin, *out["tahmin_aralik_1sigma_m"]))
    for e in ("loftr", "xfeatlg"):
        if f"olculen_medyan_m_{e}" in out:
            print("  olculen (%s): %.2f m" % (e, out[f"olculen_medyan_m_{e}"]))

    # 2) ucus ici: ic nokta az olan yerde hata buyuk mu
    z = np.load(ROOT / "results" / f"20_flight_{a.ucus}_vpair_loftr.npz")
    err = z["err"] if "err" in z.files else None
    if err is not None:
        idxs = np.linspace(0, len(err) - 1, a.ic_ornek).astype(int)
        inl = np.array([_tek(why, a.ucus, matcher, int(i)) for i in idxs])
        e = err[idxs]
        ok = np.isfinite(e)
        dus = ok & (inl < 40)
        yuk = ok & (inl >= 40)
        out["ucus_ici"] = {
            "n": int(ok.sum()),
            "ic_nokta_lt40_oran": float(dus.sum() / max(1, ok.sum())),
            "medyan_hata_ic_lt40": float(np.median(e[dus])) if dus.any() else None,
            "medyan_hata_ic_ge40": float(np.median(e[yuk])) if yuk.any() else None,
            "spearman": _spearman(inl[ok], e[ok]),
        }
        print("ucus ici (%d kare): ic<40 oran %%%.0f | medyan hata ic<40 %s m, ic>=40 %s m | spearman %.2f"
              % (ok.sum(), out["ucus_ici"]["ic_nokta_lt40_oran"] * 100,
                 _f(out["ucus_ici"]["medyan_hata_ic_lt40"]),
                 _f(out["ucus_ici"]["medyan_hata_ic_ge40"]),
                 out["ucus_ici"]["spearman"]))
        np.savez(ROOT / "results" / "52_vpair_ucus_ici.npz", idx=idxs, ic=inl, err=e)

    (ROOT / "results" / "52_vpair_zorluk.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("results/52_vpair_zorluk.json yazildi")


def _tek(why, fid, matcher, i):
    """Tek karede gercek konumda ic nokta (21'deki olcumun aynisi)."""
    import cv2
    from src.flight import load_flight
    from src.geo import SatelliteMap
    global _F, _S, _Q
    if "_F" not in globals():
        _F = load_flight(why.DATA, fid)
        _S = SatelliteMap(_F.satellite_path)
        _Q = np.load(why.CACHE / f"northup_{fid}_640.npy", mmap_mode="r")
    r = _F.df.iloc[i]
    if not _S.contains(float(r.lat), float(r.lon)):
        return 0
    crop, _, _, _ = _S.crop_meters(float(r.lat), float(r.lon), 400.0, 640)
    pa, pb, _ = matcher.match(
        cv2.cvtColor(np.ascontiguousarray(_Q[i]), cv2.COLOR_RGB2GRAY),
        cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY))
    if len(pa) < 30:
        return 0
    H, mask = cv2.findHomography(pa.astype(np.float32), pb.astype(np.float32),
                                 cv2.USAC_MAGSAC, 4.0, maxIters=10_000,
                                 confidence=0.999)
    return int(mask.sum()) if mask is not None else 0


def _spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def _f(v):
    return "-" if v is None else "%.1f" % v


if __name__ == "__main__":
    main()
