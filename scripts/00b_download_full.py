"""UAV-VisLoc tam kümesini (11 uçuş, ~24 GB) Hugging Face aynasından indirir.

Hedef: $GEOANCHOR_DATA/full/<uçuş>/...  (20_multiflight.py buradan okur)

Hugging Face hız sınırına takılınca bekleyip devam eder. Bitti kararı
kütüphanenin dönüşüne değil diske bakılarak verilir: her dosya var ve boyutu
depodaki boyutla aynı olmalı (snapshot_download bağlantı hatasında da
"bitti" gibi dönebiliyor, bkz. ILERLEME.md Faz 7).

    python scripts/00b_download_full.py            # hepsi
    python scripts/00b_download_full.py 03 04 06   # yalnızca bunlar
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from huggingface_hub import HfApi, hf_hub_download  # noqa: E402
from src import paths  # noqa: E402

REPO = "mvidem/UAV-VisLoc"


def missing(files, root):
    out = []
    for f in files:
        p = root / f.path
        if not p.exists() or p.stat().st_size != f.size:
            out.append(f)
    return out


def main(flights):
    root = paths.FULL
    root.mkdir(parents=True, exist_ok=True)
    api = HfApi()
    files = [f for f in api.list_repo_tree(REPO, repo_type="dataset", recursive=True)
             if getattr(f, "size", None) is not None and not f.path.startswith(".")]
    if flights:
        files = [f for f in files if f.path.split("/")[0] in flights or "/" not in f.path]
    total = sum(f.size for f in files)
    print(f"{len(files)} dosya, {total / 1e9:.2f} GB -> {root}", flush=True)

    wait = 30
    while True:
        todo = missing(files, root)
        if not todo:
            print("TAMAM: bütün dosyalar diskte ve boyutları doğru.", flush=True)
            return
        left = sum(f.size for f in todo)
        print(f"kalan {len(todo)} dosya, {left / 1e9:.2f} GB", flush=True)
        try:
            for i, f in enumerate(todo, 1):
                hf_hub_download(REPO, f.path, repo_type="dataset", local_dir=root)
                if i % 100 == 0:
                    print(f"  {i}/{len(todo)}", flush=True)
            wait = 30
        except Exception as e:  # hız sınırı / bağlantı: bekle, diskten yeniden say
            print(f"  hata: {type(e).__name__}: {str(e)[:120]} -> {wait} sn bekleniyor", flush=True)
            time.sleep(wait)
            wait = min(wait * 2, 600)


if __name__ == "__main__":
    main(set(sys.argv[1:]))
