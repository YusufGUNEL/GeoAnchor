"""AsyncLocalizer(sync=True) senkron hatla (SequentialLocalizer.step) aynı konumu vermeli.

Uçuş 03'ün ilk 40 karesi, 07 ile aynı önbellek ve odometri. Süre ~1 dk (GPU).
Asenkron modun kendisi burada test edilmiyor; onu scripts/41_gercek_zaman.py ölçüyor.
"""
import importlib.util
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
N = 40


def _load_07():
    spec = importlib.util.spec_from_file_location("s07", ROOT / "scripts" / "07_sequential.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _build(m):
    from src.geo import SatelliteMap
    from src.localize import SingleFrameLocalizer
    from src.matching import LoFTRMatcher
    from src.particle_filter import PFConfig
    from src.sequential import SequentialLocalizer
    flight = m.load_flight(str(m.paths.RAW), "03")
    sat = SatelliteMap(flight.satellite_path)
    g = np.load(m.CACHE / "tilegrid_03.npz")
    te = np.load(m.CACHE / "tile_emb_448.npy")
    loc = SingleFrameLocalizer(sat, g["lat"], g["lon"], te, LoFTRMatcher(size=640), m.ATT)
    d = flight.df
    seq = SequentialLocalizer(sat, loc, m.ATT, float(d["lat"].iloc[0]), float(d["lon"].iloc[0]),
                              pf_cfg=PFConfig(n_particles=600), seed=0)
    return flight, sat, seq


def test_sync_matches_sequential():
    need = [ROOT / "results" / "06_odometry.npz"]
    m = _load_07()
    if not all(p.exists() for p in need) or not (m.CACHE / "northup_03_640.npy").exists():
        pytest.skip("önbellek yok (README hattı 06'ya kadar koşulmalı)")
    from src.realtime import AsyncLocalizer

    q = np.load(m.CACHE / "northup_03_640.npy", mmap_mode="r")
    qe = np.load(m.CACHE / "query_emb_448.npy")
    odo = np.load(ROOT / "results" / "06_odometry.npz")

    def inputs(i):
        dn = de = None
        if i > 0 and np.isfinite(odo["d_north"][i - 1]):
            dn, de = float(odo["d_north"][i - 1]), float(odo["d_east"][i - 1])
        return cv2.cvtColor(np.ascontiguousarray(q[i]), cv2.COLOR_RGB2GRAY), dn, de

    flight, sat, seq = _build(m)
    d = flight.df
    ref = []
    for i in range(N):
        r = d.iloc[i]
        g, dn, de = inputs(i)
        res = seq.step(g, qe[i], float(r.Kappa), float(r.Omega), float(r.height),
                       float(r.Phi1), dn, de)
        ref.append((res.north, res.east))
    sat.close()

    flight, sat, seq = _build(m)
    al = AsyncLocalizer(seq, embed_fn=lambda i: qe[i], sync=True)
    got = []
    for i in range(N):
        r = d.iloc[i]
        g, dn, de = inputs(i)
        n_, e_, _ = al.push(i, g, i, float(r.Kappa), float(r.Omega), float(r.height),
                            float(r.Phi1), dn, de)
        got.append((n_, e_))
    sat.close()

    np.testing.assert_allclose(np.array(got), np.array(ref), atol=1e-6)
