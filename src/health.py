"""Konum sağlığı: süzgeç yayılımından otopilota verilecek belirsizlik ve "güvenilmez" bayrağı.

Parçacık süzgecinin kendi kovaryansı gerçek hatayı küçük gösterir: eşleme
yanlış yerde tutunca bulut oraya çöker ve "eminim" der. Bu yüzden bildirilen
sigma üç terimden kurulur ve katsayılar kayıtlı uçuşlarda ölçülen hataya göre
ayarlanır (scripts/42_saglik.py):

    sigma = sqrt((a * sigma_pf)^2 + b^2 + (c * d)^2)

sigma_pf  süzgeç kovaryansının büyük ekseni (m)
d         son kabul edilen eşlemeden bu yana odometriyle katedilen yol (m);
          eşleme yokken odometri kayar, kayma yolla büyür
a, b, c   kalibrasyon katsayıları

Güvenilmez: sigma eşiği aştı ya da son N karedir eşleme yok.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class HealthConfig:
    a: float = 1.0          # süzgeç yayılımı çarpanı
    b: float = 10.0         # taban belirsizlik (m)
    c: float = 0.1          # eşlemesiz yol başına büyüme (m/m)
    sigma_max_m: float = 50.0
    max_frames_no_fix: int = 10


def sigma_pf(cov: np.ndarray) -> np.ndarray:
    """2x2 kovaryansın (ya da (N,2,2) yığınının) büyük ekseni, metre."""
    cov = np.asarray(cov, float)
    tr = cov[..., 0, 0] + cov[..., 1, 1]
    det = cov[..., 0, 0] * cov[..., 1, 1] - cov[..., 0, 1] ** 2
    lam = tr / 2 + np.sqrt(np.maximum(tr ** 2 / 4 - det, 0.0))
    return np.sqrt(np.maximum(lam, 0.0))


def reported_sigma(s_pf, dist_since_fix_m, cfg: HealthConfig):
    s_pf = np.asarray(s_pf, float)
    d = np.asarray(dist_since_fix_m, float)
    return np.sqrt((cfg.a * s_pf) ** 2 + cfg.b ** 2 + (cfg.c * d) ** 2)


class HealthMonitor:
    """Kare kare çağrılır; son eşlemeden bu yana yolu ve kare sayısını tutar."""

    def __init__(self, cfg: HealthConfig | None = None):
        self.cfg = cfg or HealthConfig()
        self.dist = 0.0
        self.frames = 0
        self.last_step = 0.0

    def update(self, cov: np.ndarray, measured: bool,
               d_north: float | None = None, d_east: float | None = None) -> dict:
        if d_north is not None and d_east is not None and np.isfinite(d_north):
            self.last_step = float(np.hypot(d_north, d_east))
        if measured:
            self.dist, self.frames = 0.0, 0
        else:
            # odometri yoksa süzgeç gibi son adımla ilerlediğini varsay
            self.frames += 1
            self.dist += self.last_step
        s = float(reported_sigma(sigma_pf(cov), self.dist, self.cfg))
        bad = s > self.cfg.sigma_max_m or self.frames >= self.cfg.max_frames_no_fix
        return {"sigma_m": s, "guvenilir": not bad,
                "esleme_yok_kare": self.frames, "esleme_yok_yol_m": self.dist}
