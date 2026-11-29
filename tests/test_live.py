"""LiveLocalizer: ham JPEG + duruş bilgisinden konum, önbellek yok (yol haritası 1.2).

Uçuş 03'ün ilk 150 karesi, senkron mod, LoFTR; regresyon testiyle aynı eşik
(tabanın ~%20 üstü). Ayrıca her karede sağlık çıktısı dolu olmalı.
Gerekenler: uçuş 03 ham verisi ve tilegrid/tile_emb önbelleği. Süre ~2 dk (GPU).
"""
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
N = 150


def test_live_first_150_frames():
    import cv2
    from src import paths
    from src.flight import load_flight
    from src.geo import SatelliteMap
    from src.geometry import AttitudeModel
    from src.live import LiveLocalizer

    if not (paths.CACHE / "tile_emb_448.npy").exists() or not (paths.RAW / "03").exists():
        pytest.skip("uçuş 03 verisi ya da karo önbelleği yok")
    flight = load_flight(str(paths.RAW), "03")
    sat = SatelliteMap(flight.satellite_path)
    g = np.load(paths.CACHE / "tilegrid_03.npz")
    te = np.load(paths.CACHE / "tile_emb_448.npy")
    d = flight.df
    att = AttitudeModel(pitch_bias_deg=2.006, roll_bias_deg=-0.137)   # 07 ile aynı
    live = LiveLocalizer(sat, g["lat"], g["lon"], te, att, 0.1142,
                         float(d["lat"].iloc[0]), float(d["lon"].iloc[0]),
                         matcher="loftr", sync=True)
    err, sig = [], []
    try:
        for i in range(N):
            r = d.iloc[i]
            o = live.push(cv2.imread(str(flight.image_path(i))),
                          {"yaw": r.Phi1, "pitch": r.Kappa, "roll": r.Omega, "height": r.height},
                          float(r.t_s))
            assert np.isfinite(o["lat"]) and o["cov"].shape == (2, 2)
            err.append(np.hypot(o["north"] - r.north_m, o["east"] - r.east_m))
            sig.append(o["saglik"]["sigma_m"])
    finally:
        live.close()
        sat.close()
    assert np.median(err) <= 9.0, np.median(err)
    assert np.all(np.isfinite(sig)) and min(sig) > 0
