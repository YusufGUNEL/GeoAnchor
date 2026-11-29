"""Sağlık çıktısının kalibrasyonu (yol haritası 1.6).

Girdi: 20_multiflight'ın kare başına kaydettiği süzgeç kovaryansı, ölçüm
bayrağı, odometri ve gerçek hata (results/20_flight_<id>_<tag>.npz).

1) Ham süzgeç: bildirilen 2*sigma_pf gerçek hatanın ne kadarını kapsıyor?
2) src/health.py modeli: a, b, c katsayıları bir uçuş dışarıda bırakılarak
   (kalan 9 uçuşta) seçilir, dışarıda kalan uçuşta ölçülür. Seçim ölçütü:
   eğitim uçuşlarında ortalama kapsama >= %92 olan en dar sigma.
3) "Güvenilmez" bayrağı: hata > 50 m olan karelerin ne kadarını yakalıyor,
   hata <= 20 m olan karelerin ne kadarını boşuna işaretliyor.

    python scripts/42_saglik.py --tag xfeatlg_cov
    python scripts/42_saglik.py --tag "xfeatlg_cov xfeatlg_m2 xfeatlg_m4" --out 42_saglik_karma
Çıktı: results/<out>.json, figures/<out>.png
"""
import sys
import json
import argparse
import itertools
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np  # noqa: E402

from src.health import HealthConfig, reported_sigma, sigma_pf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FLIGHTS = ["01", "02", "03", "04", "05", "06", "08", "09", "10", "11"]
A = [1, 1.5, 2, 3, 4, 6, 8]
B = [2, 5, 8, 12, 16, 20, 30]
C = [0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5]
HEDEF = 0.94


def load(fid, tag):
    z = np.load(ROOT / "results" / f"20_flight_{fid}_{tag}.npz")
    err, cov, meas = z["err"], z["cov"], z["measured"].astype(bool)
    step = np.r_[np.nan, np.hypot(z["odo_dn"], z["odo_de"])]   # kare i-1 -> i
    vo_ok = np.isfinite(step)
    # odometri tutmayan karede süzgeç son geçerli adımla ilerliyor (ölü hesap)
    last = 0.0
    for i in range(len(step)):
        if vo_ok[i]:
            last = step[i]
        else:
            step[i] = last
    d_vo, d_dr = np.zeros(len(err)), np.zeros(len(err))
    nofix = np.zeros(len(err), int)
    for i in range(1, len(err)):
        if meas[i]:
            continue
        d_vo[i] = d_vo[i - 1] + (step[i] if vo_ok[i] else 0.0)
        d_dr[i] = d_dr[i - 1] + (0.0 if vo_ok[i] else step[i])
        nofix[i] = nofix[i - 1] + 1
    ok = np.isfinite(err) & np.isfinite(cov).all(axis=(1, 2))
    return {"err": err[ok], "spf": sigma_pf(cov[ok]), "dvo": d_vo[ok], "ddr": d_dr[ok],
            "nofix": nofix[ok]}


def sig(d, cfg):
    return reported_sigma(d["spf"], d["dvo"], d["ddr"], cfg)


def coverage(d, cfg, k=2.0):
    s = sig(d, cfg)
    return float((d["err"] <= k * s).mean()), float(np.median(s))


def fit(train):
    best = None
    for a, b, cv, cd in itertools.product(A, B, C, C):
        if cd < cv:                      # ölü hesap odometriden iyi olamaz
            continue
        cfg = HealthConfig(a=a, b=b, c_vo=cv, c_dr=cd)
        cv = [coverage(train[f], cfg) for f in train]
        cov_m = float(np.mean([x[0] for x in cv]))
        width = float(np.median(np.concatenate(
            [sig(train[f], cfg) for f in train])))
        if cov_m >= HEDEF and (best is None or width < best[0]):
            best = (width, cfg)
    return best[1] if best else HealthConfig(a=A[-1], b=B[-1], c_vo=C[-1], c_dr=C[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="xfeatlg_cov",
                    help="boşluklu liste: koşular uçuş bazında birleştirilir")
    ap.add_argument("--out", default="42_saglik")
    a = ap.parse_args()
    tags = a.tag.split()
    D = {}
    for f in FLIGHTS:
        parts = [load(f, t) for t in tags]
        D[f] = {k: np.concatenate([p_[k] for p_ in parts]) for k in parts[0]}

    out = {"tag": a.tag, "hedef_egitim_kapsama": HEDEF, "ucuslar": {}}
    allerr, allsig, allflag = [], [], []
    print("ucus | ham 2σ kapsama | LOFO 2σ kapsama | medyan σ (m) | a  b  c_vo c_dr")
    for f in FLIGHTS:
        cfg = fit({g: D[g] for g in FLIGHTS if g != f})
        d = D[f]
        raw = float((d["err"] <= 2 * d["spf"]).mean())
        cv, med_s = coverage(d, cfg)
        s = sig(d, cfg)
        flag = (s > cfg.sigma_max_m) | (d["nofix"] >= cfg.max_frames_no_fix)
        allerr.append(d["err"])
        allsig.append(s)
        allflag.append(flag)
        out["ucuslar"][f] = {"n": int(len(d["err"])), "ham_2sigma_kapsama": raw,
                             "lofo_2sigma_kapsama": cv, "medyan_sigma_m": med_s,
                             "a": cfg.a, "b": cfg.b, "c_vo": cfg.c_vo, "c_dr": cfg.c_dr,
                             "bayrak_orani": float(flag.mean())}
        print(f" {f}  |     %{raw*100:5.1f}     |     %{cv*100:5.1f}      |   {med_s:7.1f}    | "
              f"{cfg.a:g} {cfg.b:g} {cfg.c_vo:g} {cfg.c_dr:g}")
    e, s, fl = map(np.concatenate, (allerr, allsig, allflag))
    big, small = e > 50, e <= 20
    out["toplam"] = {
        "n": int(len(e)),
        "ham_2sigma_kapsama": float(np.mean([out["ucuslar"][f]["ham_2sigma_kapsama"] for f in FLIGHTS])),
        "lofo_2sigma_kapsama_kare": float((e <= 2 * s).mean()),
        "lofo_2sigma_kapsama_ucus_ort": float(np.mean([out["ucuslar"][f]["lofo_2sigma_kapsama"] for f in FLIGHTS])),
        "lofo_2sigma_kapsama_en_dusuk_ucus": float(min(out["ucuslar"][f]["lofo_2sigma_kapsama"] for f in FLIGHTS)),
        "hata_50m_ustu_kare": int(big.sum()),
        "bayrak_yakalama_50m_ustu": float(fl[big].mean()) if big.any() else float("nan"),
        "bayrak_bosuna_20m_alti": float(fl[small].mean()),
    }
    cfg_all = fit(D)
    out["tum_ucuslarla_katsayi"] = {"a": cfg_all.a, "b": cfg_all.b,
                                    "c_vo": cfg_all.c_vo, "c_dr": cfg_all.c_dr}
    t = out["toplam"]
    print(f"\nkare bazında LOFO 2σ kapsama %{t['lofo_2sigma_kapsama_kare']*100:.1f}, "
          f"uçuş ortalaması %{t['lofo_2sigma_kapsama_ucus_ort']*100:.1f}, "
          f"en düşük uçuş %{t['lofo_2sigma_kapsama_en_dusuk_ucus']*100:.1f}")
    print(f"bayrak: >50 m karelerin %{t['bayrak_yakalama_50m_ustu']*100:.1f}'ini yakalıyor, "
          f"<=20 m karelerin %{t['bayrak_bosuna_20m_alti']*100:.1f}'ini boşuna işaretliyor")
    print("tüm uçuşlarla seçilen katsayılar:", out["tum_ucuslarla_katsayi"])
    (ROOT / "results" / f"{a.out}.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # kalibrasyon grafiği: k*sigma içinde kalan oran, k'ya karşı
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ks = np.linspace(0.25, 4, 40)
    fig, ax = plt.subplots(figsize=(5.5, 4))
    for f, ee, ss in zip(FLIGHTS, allerr, allsig):
        ax.plot(ks, [(ee <= k * ss).mean() for k in ks], color="0.7", lw=1)
    ax.plot(ks, [(e <= k * s).mean() for k in ks], color="C0", lw=2.5, label="10 uçuş (LOFO)")
    ax.plot(ks, 1 - np.exp(-ks ** 2 / 2), "k--", lw=1, label="ideal (2B Gauss)")
    ax.axvline(2, color="C3", lw=0.8)
    ax.axhline(0.9, color="C3", lw=0.8)
    ax.set_xlabel("k (bildirilen σ'nın katı)")
    ax.set_ylabel("hatası k·σ içinde kalan kare oranı")
    ax.set_ylim(0, 1)
    ax.legend(loc="lower right")
    ax.set_title("Bildirilen belirsizliğin kalibrasyonu")
    fig.tight_layout()
    fig.savefig(ROOT / "figures" / f"{a.out}.png", dpi=130)
    print(f"yazıldı: results/{a.out}.json, figures/{a.out}.png")


if __name__ == "__main__":
    main()
