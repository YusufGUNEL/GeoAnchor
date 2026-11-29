"""Canlı konumlandırıcı: ham kare + duruş bilgisi girer, konum + belirsizlik + sağlık çıkar.

Önbellek yok; kuzey-yukarı çevirme, görsel odometri, DINOv2 gömmesi, uydu
eşlemesi ve parçacık süzgeci içeride yapılır. Eşleme ayrı iş parçacığında
çalışır (src/realtime.py), konum her karede odometriyle hemen yayınlanır.

Uçuşa bağlı girdiler kurucuya verilir: uydu haritası, karo veritabanı,
kamera montaj sapması (AttitudeModel) ve İHA yer örnekleme aralığı (m/px).

    live = LiveLocalizer(sat, tile_lat, tile_lon, tile_emb, att, drone_gsd, lat0, lon0)
    out = live.push(frame_bgr, {"yaw": .., "pitch": .., "roll": .., "height": ..}, t)
    out["lat"], out["lon"], out["cov"], out["saglik"]
    live.close()
"""
from __future__ import annotations

import time

import cv2
import numpy as np

from .features import Dinov2Embedder
from .geo import SatelliteMap
from .geometry import AttitudeModel
from .health import HealthConfig, assess
from .localize import SingleFrameLocalizer
from .matching import LoFTRMatcher, make_matcher
from .odometry import VisualOdometry
from .particle_filter import PFConfig
from .preprocess import drone_to_northup
from .realtime import AsyncLocalizer
from .sequential import SequentialLocalizer

TILE_M, OUT_PX = 300.0, 640


class LiveLocalizer:
    def __init__(self, sat: SatelliteMap, tile_lat, tile_lon, tile_emb,
                 att: AttitudeModel, drone_gsd: float, lat0: float, lon0: float,
                 matcher: str = "xfeat-lg", sync: bool = False,
                 pf_cfg: PFConfig | None = None, health_cfg: HealthConfig | None = None,
                 embedder: Dinov2Embedder | None = None, seed: int = 0, **seq_kw):
        self.sat, self.att, self.drone_gsd = sat, att, drone_gsd
        m = LoFTRMatcher(size=OUT_PX) if matcher == "loftr" else make_matcher(matcher)
        loc = SingleFrameLocalizer(sat, tile_lat, tile_lon, tile_emb, m, att)
        self.seq = SequentialLocalizer(sat, loc, att, lat0, lon0,
                                       pf_cfg=pf_cfg or PFConfig(n_particles=600),
                                       seed=seed, **seq_kw)
        self.emb = embedder or Dinov2Embedder(img_size=448, mode="both")
        self.emb.embed(np.zeros((1, OUT_PX, OUT_PX, 3), np.uint8), batch=1)  # CUDA ısınması
        self.vo = VisualOdometry(m_per_px=TILE_M / OUT_PX)
        self.al = AsyncLocalizer(self.seq, embed_fn=lambda rgb: self.emb.embed(rgb[None], batch=1)[0],
                                 sync=sync)
        self.hcfg = health_cfg or HealthConfig()
        self.k = -1
        self._prev = None                 # (gri kare, duruş kaynaklı merkez kayması)
        self.cum_vo = []                  # kare k'ya kadar odometriyle geçilen yol (m)
        self.cum_dr = []                  # kare k'ya kadar ölü hesapla geçilen yol (m)
        self._last_step = 0.0
        self.ms = {}                      # son çağrının adım süreleri

    def push(self, frame_bgr: np.ndarray, imu: dict, t: float | None = None) -> dict:
        """Yeni kare. imu: yaw/pitch/roll (derece), height (m). Konum sözlüğü döndürür."""
        t0 = time.perf_counter()
        self.k += 1
        yaw, pitch, roll, h = (float(imu[x]) for x in ("yaw", "pitch", "roll", "height"))
        nu = drone_to_northup(frame_bgr, yaw, self.drone_gsd, self.sat.gsd, TILE_M,
                              yaw_sign=-1.0, out_px=OUT_PX)
        gray = cv2.cvtColor(nu, cv2.COLOR_BGR2GRAY)
        t1 = time.perf_counter()

        # odometri; kamera eğikse görüntü merkezi İHA'nın altından kayar, bu
        # kayma yalnızca uçağın kendi sensörleriyle düzeltilir (06 ile aynı)
        fwd, rgt = self.att.offset_body(np.array([pitch]), np.array([roll]), np.array([h]))
        yr = np.radians(yaw)
        off = (float(fwd[0] * np.cos(yr) - rgt[0] * np.sin(yr)),
               float(fwd[0] * np.sin(yr) + rgt[0] * np.cos(yr)))
        dn = de = None
        vo_ok = False
        if self._prev is not None:
            s = self.vo.step(self._prev[0], gray)
            if s.ok:
                dn = s.d_north_m - (off[0] - self._prev[1][0])
                de = s.d_east_m - (off[1] - self._prev[1][1])
                self._last_step = float(np.hypot(dn, de))
                vo_ok = True
        self._prev = (gray, off)
        # odometri tutmazsa süzgeç son adımla ilerliyor; sağlık da aynısını sayar
        st = self._last_step if self.k else 0.0
        self.cum_vo.append((self.cum_vo[-1] if self.k else 0.0) + (st if vo_ok else 0.0))
        self.cum_dr.append((self.cum_dr[-1] if self.k else 0.0) + (0.0 if vo_ok else st))
        t2 = time.perf_counter()

        rgb = cv2.cvtColor(nu, cv2.COLOR_BGR2RGB)
        n_, e_, _ = self.al.push(self.k, gray, rgb, pitch, roll, h, yaw, dn, de)
        t3 = time.perf_counter()
        self.ms = {"kuzey": (t1 - t0) * 1e3, "odometri": (t2 - t1) * 1e3, "yayin": (t3 - t2) * 1e3}

        out = {"k": self.k, "t": t, "north": n_, "east": e_,
               "lat": float("nan"), "lon": float("nan"), "cov": None, "saglik": None}
        if not np.isfinite(n_):
            return out
        lat, lon = self.seq.to_latlon(n_, e_)
        cov = self.al.live.covariance()
        fix = self.al.last_fix
        d_vo = self.cum_vo[self.k] - (self.cum_vo[fix] if fix >= 0 else 0.0)
        d_dr = self.cum_dr[self.k] - (self.cum_dr[fix] if fix >= 0 else 0.0)
        frames = self.k - fix if fix >= 0 else self.k + 1
        out.update(lat=float(lat), lon=float(lon), cov=cov,
                   saglik=assess(cov, d_vo, d_dr, frames, self.hcfg))
        return out

    def close(self):
        self.al.close()
