"""Konum sağlığı: süzgeç yayılımından otopilota verilecek belirsizlik ve "güvenilmez" bayrağı.

Parçacık süzgecinin kendi kovaryansı gerçek hatayı küçük gösterir: eşleme
yanlış yerde tutunca bulut oraya çöker ve "eminim" der. Bu yüzden bildirilen
sigma dört terimden kurulur ve katsayılar kayıtlı uçuşlarda ölçülen hataya göre
ayarlanır (scripts/42_saglik.py):

    sigma = sqrt((a * sigma_pf)^2 + b^2 + (c_vo * d_vo)^2 + (c_dr * d_dr)^2)

sigma_pf  süzgeç kovaryansının büyük ekseni (m)
d_vo      son kabul edilen eşlemeden bu yana odometriyle katedilen yol (m)
d_dr      aynı aralıkta odometri tutmadığı için ölü hesapla geçilen yol (m);
          yön ataletsel birimden, hız geçmişten geldiği için çok daha hızlı kayar
a, b, c_vo, c_dr  kalibrasyon katsayıları

Güvenilmez: sigma eşiği aştı ya da son N karedir eşleme yok.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class HealthConfig:
    # varsayılanlar: scripts/42_saglik.py --out 42_saglik_karma, 10 uçuş, senkron
    # koşu + eşlemenin her 2. ve 4. karede yapıldığı koşular birlikte
    a: float = 1.0          # süzgeç yayılımı çarpanı
    b: float = 16.0         # taban belirsizlik (m)
    c_vo: float = 0.2       # odometriyle geçilen yol başına büyüme (m/m)
    c_dr: float = 1.5       # ölü hesapla geçilen yol başına büyüme (m/m)
    sigma_max_m: float = 50.0
    max_frames_no_fix: int = 10


def sigma_pf(cov: np.ndarray) -> np.ndarray:
    """2x2 kovaryansın (ya da (N,2,2) yığınının) büyük ekseni, metre."""
    cov = np.asarray(cov, float)
    tr = cov[..., 0, 0] + cov[..., 1, 1]
    det = cov[..., 0, 0] * cov[..., 1, 1] - cov[..., 0, 1] ** 2
    lam = tr / 2 + np.sqrt(np.maximum(tr ** 2 / 4 - det, 0.0))
    return np.sqrt(np.maximum(lam, 0.0))


def reported_sigma(s_pf, d_vo, d_dr, cfg: HealthConfig):
    s_pf, d_vo, d_dr = (np.asarray(x, float) for x in (s_pf, d_vo, d_dr))
    return np.sqrt((cfg.a * s_pf) ** 2 + cfg.b ** 2
                   + (cfg.c_vo * d_vo) ** 2 + (cfg.c_dr * d_dr) ** 2)


def assess(cov, d_vo: float, d_dr: float, frames_since_fix: int, cfg: HealthConfig) -> dict:
    """Tek kare için sigma ve bayrak."""
    s = float(reported_sigma(sigma_pf(cov), d_vo, d_dr, cfg))
    bad = s > cfg.sigma_max_m or frames_since_fix >= cfg.max_frames_no_fix
    return {"sigma_m": s, "guvenilir": not bad, "esleme_yok_kare": int(frames_since_fix),
            "odometri_yol_m": float(d_vo), "olu_hesap_yol_m": float(d_dr)}


class HealthMonitor:
    """Kare kare çağrılır (senkron hat); son eşlemeden bu yana yolu ve kare sayısını tutar."""

    def __init__(self, cfg: HealthConfig | None = None):
        self.cfg = cfg or HealthConfig()
        self.d_vo = self.d_dr = 0.0
        self.frames = 0
        self.last_step = 0.0

    def update(self, cov: np.ndarray, measured: bool,
               d_north: float | None = None, d_east: float | None = None) -> dict:
        vo_ok = d_north is not None and d_east is not None and bool(np.isfinite(d_north))
        if vo_ok:
            self.last_step = float(np.hypot(d_north, d_east))
        if measured:
            self.d_vo = self.d_dr = 0.0
            self.frames = 0
        else:
            # odometri yoksa süzgeç son adımla ilerliyor (ölü hesap)
            self.frames += 1
            if vo_ok:
                self.d_vo += self.last_step
            else:
                self.d_dr += self.last_step
        return assess(cov, self.d_vo, self.d_dr, self.frames, self.cfg)
