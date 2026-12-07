"""Faz 41: LoFTR'de yeniden konumlanma denemelerinin ic nokta dagilimi.

Faz 40'ta xfeat-lg'ye gore secilen esik (100 ic nokta) LoFTR'de 8/10 ucusta p90'i
bozdu. Soru: LoFTR'de dogru ve yanlis yeniden konumlanmalar ic nokta sayisiyla
ayrilabiliyor mu, ayriliyorsa esik kac olmali?

Girdi: 20_multiflight.py --tag loftr_yk1500_ic100_tani ile yazilan NPZ'lerdeki
reloc dizisi [disk_ic, disk_hata_m, son_ic, son_hata_m, kabul].
Kullanim: python scripts/55_yakalama_ic_dagilim.py [--tag loftr_yk1500_ic100_tani]
"""
import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
DOGRU_M = 150.0          # yeniden konumlanma bu kadar yakinsa "dogru" (yakalama diski 1500 m)
ESIKLER = [0, 50, 100, 150, 200, 300, 400, 600, 800]


def ozet(ic, dogru, bulundu):
    out = {}
    for t in ESIKLER:
        k = bulundu & (ic >= t)   # eslesme bulunamayan deneme kabul edilemez
        out[t] = {"kabul": int(k.sum()), "dogru_kabul": int((k & dogru).sum()),
                  "yanlis_kabul": int((k & ~dogru).sum()),
                  "kesinlik": float((k & dogru).sum() / k.sum()) if k.any() else float("nan"),
                  "dogrularin_kabulu": float((k & dogru).sum() / dogru.sum())
                  if dogru.any() else float("nan")}
    return out


def yuzde(x):
    return "  ".join("p%d=%.0f" % (q, np.percentile(x, q)) for q in (10, 25, 50, 75, 90)) \
        if len(x) else "-"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="loftr_yk1500_ic100_tani")
    a = ap.parse_args()
    dosyalar = sorted(R.glob("20_flight_*_%s.npz" % a.tag))
    if not dosyalar:
        raise SystemExit("NPZ yok: %s" % a.tag)
    satirlar = []
    ucus_say = {}
    for p in dosyalar:
        z = np.load(p)
        if "reloc" not in z:
            continue
        r = z["reloc"]
        r = r[np.isfinite(r[:, 2])]
        fid = p.name.split("_")[2]
        ucus_say[fid] = len(r)
        satirlar.append(np.column_stack([np.full(len(r), int(fid)), r]))
    t = np.vstack(satirlar)
    sonuc = {"tag": a.tag, "dogru_m": DOGRU_M, "deneme_ucus": ucus_say}
    print("%d deneme, %d ucus (dogru: hata <= %.0f m)" % (len(t), len(ucus_say), DOGRU_M))
    for ad, ic_k, h_k in (("disk", 1, 2), ("son", 3, 4)):
        ic, h = t[:, ic_k], t[:, h_k]
        m = ic >= 0   # -1: bu arama denenmedi
        ic, h = ic[m], h[m]
        bulundu = np.isfinite(h)
        dogru = bulundu & (h <= DOGRU_M)
        print("\n## %s aramasi: %d deneme, %d eslesme, %d dogru" % (ad, len(ic), bulundu.sum(),
                                                                 dogru.sum()))
        print("  dogru  ic: %s" % yuzde(ic[dogru]))
        print("  yanlis ic: %s" % yuzde(ic[bulundu & ~dogru]))
        o = ozet(ic, dogru, bulundu)
        print("  esik | kabul | dogru | yanlis | kesinlik | dogrularin kabulu")
        for e, v in o.items():
            print("  %4d | %5d | %5d | %6d | %8.2f | %.2f" % (
                e, v["kabul"], v["dogru_kabul"], v["yanlis_kabul"], v["kesinlik"],
                v["dogrularin_kabulu"]))
        sonuc[ad] = {"n": int(len(ic)), "eslesme": int(bulundu.sum()), "dogru": int(dogru.sum()),
                     "dogru_ic": ic[dogru].tolist(), "yanlis_ic": ic[bulundu & ~dogru].tolist(),
                     "esik": {str(k): v for k, v in o.items()}}
    (R / "55_yakalama_ic_dagilim.json").write_text(
        json.dumps(sonuc, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
