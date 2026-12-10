"""Faz 40: Faz 39'un ayarli yeniden yakalamasi (disk 1500 m + esik 100) UAV-VisLoc'ta.

Ayni kodla kosulmus taban ve cesit JSON'larini ucus ucus karsilastirir.
Kullanim: python scripts/54_yakalama_visloc.py
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
# Faz 43: LoFTR tabani bugunku kodla yeniden kosuldu (loftr_t40); ilk satir 29.11
# kosusunu (loftr_cov) tekrarlayip tekrarlamadigini gosterir.
CIFTLER = [("LoFTR taban tekrari", "loftr_cov", "loftr_t40"),
           ("xfeat-lg", "xfeatlg_t40", "xfeatlg_yk1500_ic100"),
           ("LoFTR", "loftr_t40", "loftr_yk1500_ic100"),
           # Faz 41: LoFTR'de esik yok (yerellestiricinin kendi 40 ic noktasi)
           ("LoFTR ic0", "loftr_t40", "loftr_yk1500_ic0")]
ALAN = [("medyan_m", "medyan"), ("p90_m", "p90"), ("max_m", "en kotu"),
        ("basari_10m", "<=10 m"), ("kapsama", "kapsama"), ("loftr", "cagri/kare")]


def oku(tag):
    p = R / ("20_multiflight_%s.json" % tag)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def main():
    ozet = {}
    for ad, t_tag, c_tag in CIFTLER:
        t, c = oku(t_tag), oku(c_tag)
        ucus = sorted(k for k in t if k in c and t[k].get("durum") == "tamam"
                      and c[k].get("durum") == "tamam")
        if not ucus:
            print("%s: karsilastirilacak ucus yok" % ad)
            continue
        print("\n## %s (%d ucus)\n" % (ad, len(ucus)))
        print("| ucus | " + " | ".join("%s taban -> cesit" % b for _, b in ALAN[:4]) + " |")
        print("|---" * 5 + "|")
        satir = {}
        for k in ucus:
            hucre = []
            for a, _ in ALAN[:4]:
                x, y = t[k][a], c[k][a]
                if a == "basari_10m":
                    hucre.append("%%%.1f -> %%%.1f" % (100 * x, 100 * y))
                else:
                    hucre.append("%.1f -> %.1f" % (x, y))
            print("| %s | %s |" % (k, " | ".join(hucre)))
            satir[k] = {a: [t[k][a], c[k][a]] for a, _ in ALAN}
        top = {}
        for a, b in ALAN:
            x = np.array([t[k][a] for k in ucus], float)
            y = np.array([c[k][a] for k in ucus], float)
            top[a] = {"taban_medyan": float(np.median(x)), "cesit_medyan": float(np.median(y)),
                      "iyilesen": int((y < x).sum() if a in ("medyan_m", "p90_m", "max_m", "loftr")
                                      else (y > x).sum()),
                      "kotulesen": int((y > x).sum() if a in ("medyan_m", "p90_m", "max_m", "loftr")
                                       else (y < x).sum())}
            print("%-11s ucuslarin medyani: taban %.3f, cesit %.3f; iyilesen %d, kotulesen %d"
                  % (b, top[a]["taban_medyan"], top[a]["cesit_medyan"],
                     top[a]["iyilesen"], top[a]["kotulesen"]))
        ozet[ad] = {"ucuslar": ucus, "ucus": satir, "toplu": top}
    (R / "54_yakalama_visloc.json").write_text(
        json.dumps(ozet, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
