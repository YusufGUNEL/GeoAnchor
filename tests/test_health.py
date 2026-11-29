import numpy as np

from src.health import HealthConfig, HealthMonitor, sigma_pf


def test_sigma_pf_buyuk_eksen():
    assert np.isclose(sigma_pf(np.diag([9.0, 4.0])), 3.0)
    c = np.array([[5.0, 4.0], [4.0, 5.0]])          # özdeğerler 9 ve 1
    assert np.isclose(sigma_pf(c), 3.0)


def test_eslemesiz_yol_sigmayi_buyutur_ve_bayrak_kalkar():
    cfg = HealthConfig(a=1, b=5, c_vo=0.5, c_dr=1.0, sigma_max_m=50, max_frames_no_fix=10)
    h = HealthMonitor(cfg)
    cov = np.diag([1.0, 1.0])
    r0 = h.update(cov, measured=True)
    assert r0["guvenilir"] and np.isclose(r0["sigma_m"], np.sqrt(1 + 25))
    sig = [h.update(cov, measured=False, d_north=20.0, d_east=0.0)["sigma_m"] for _ in range(4)]
    assert all(np.diff(sig) > 0)
    r = h.update(cov, measured=False, d_north=20.0, d_east=0.0)   # 100 m odometri -> sigma > 50
    assert not r["guvenilir"] and np.isclose(r["odometri_yol_m"], 100.0)
    assert h.update(cov, measured=True)["guvenilir"]              # eşleme gelince sıfırlanır


def test_olu_hesap_odometriden_hizli_buyur():
    cfg = HealthConfig(a=1, b=1, c_vo=0.1, c_dr=1.0)
    cov = np.diag([1.0, 1.0])
    vo, dr = HealthMonitor(cfg), HealthMonitor(cfg)
    for h in (vo, dr):
        h.update(cov, measured=True, d_north=10.0, d_east=0.0)    # son adım 10 m
    a = vo.update(cov, measured=False, d_north=10.0, d_east=0.0)
    b = dr.update(cov, measured=False)                             # odometri yok: son adım tekrar
    assert np.isclose(b["olu_hesap_yol_m"], 10.0) and a["sigma_m"] < b["sigma_m"]


def test_uzun_eslemesizlik_bayragi():
    h = HealthMonitor(HealthConfig(c_vo=0.0, c_dr=0.0, max_frames_no_fix=3))
    cov = np.diag([1.0, 1.0])
    flags = [h.update(cov, measured=False)["guvenilir"] for _ in range(3)]
    assert flags == [True, True, False]
