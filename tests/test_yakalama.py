import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "scripts" / "20_multiflight.py"
_spec = importlib.util.spec_from_file_location("multiflight", _p)
mf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mf)


def test_disk_kapaliyken_esik_yok():
    assert mf.yakalama_ic_sec("xfeat-lg", 0.0, None) == 0
    assert mf.yakalama_ic_sec("loftr", 0.0, None) == 0


def test_disk_acikken_esik_esleyiciye_bagli():
    assert mf.yakalama_ic_sec("xfeat-lg", 1500.0, None) == 100
    assert mf.yakalama_ic_sec("loftr", 1500.0, None) == 0


def test_acik_verilen_esik_korunur():
    assert mf.yakalama_ic_sec("loftr", 1500.0, 100) == 100
    assert mf.yakalama_ic_sec("xfeat-lg", 1500.0, 0) == 0
