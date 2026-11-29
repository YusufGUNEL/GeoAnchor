"""Gerçek zamanlı çalışma: odometri her karede, uydu eşlemesi ayrı iş parçacığında.

Senkron hatta (SequentialLocalizer.step) her kare eşlemeyi bekler; eşleme bir
karede 2 sn sürerse o karenin konumu da 2 sn gecikir. Burada iki süzgeç var:

  gecikmeli süzgeç (seq.pf) : eşleme iş parçacığına ait. Son ölçülen karede durur.
  canlı süzgeç (live)       : ana iş parçacığına ait. Gecikmeli süzgecin son
                              kopyasından başlar, sonraki karelerin odometrisini
                              uygular. Her karede birkaç milisaniyede konum verir.

Eşleme bir kareyi bitirdiğinde, o kareyle şimdi arasındaki odometri artışları
gecikmeli süzgece değil kopyasına yeniden uygulanır; ölçüm böylece ait olduğu
karenin zamanında süzgece girmiş olur. Eşleştirici meşgulken gelen kareler
eşlemeye girmez, yalnızca odometriyle geçilir; boşalınca en yeni kareyi alır.

sync=True eşlemeyi push() içinde yapar; çıktı SequentialLocalizer.step ile
birebir aynıdır (test: tests/test_realtime.py).
"""
from __future__ import annotations

import threading
import time

import numpy as np

from .particle_filter import ParticleFilter
from .sequential import SequentialLocalizer


class AsyncLocalizer:
    def __init__(self, seq: SequentialLocalizer, embed_fn, sync: bool = False, seed: int = 1):
        self.seq = seq
        self.embed = embed_fn                       # renkli kare -> DINOv2 gömmesi
        self.sync = sync
        self.lock = threading.Condition()
        self.odo: list[tuple] = []                  # kare k'ya giren artış: (yaw, dn, de)
        self.job = None                             # eşlenmeyi bekleyen en yeni kare
        self.anchor = None                          # (kare, parçacıklar, ağırlıklar)
        self.worker_k = -1                          # seq.pf hangi karede
        self.live = ParticleFilter(seq.pf.cfg, rng=np.random.default_rng(seed))
        self.live_k = -1
        self.live_base = -1                         # canlı süzgecin dayandığı ölçüm karesi
        self.results = {}                           # kare -> StepResult (eşlenenler)
        self.done_at = {}                           # kare -> eşlemenin bittiği an (perf_counter)
        self.last_fix = -1                          # eşlemenin kabul edildiği son kare
        self._stop = False
        self.thread = None
        if not sync:
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    # --- ana iş parçacığı ---
    def push(self, k, gray, rgb, pitch, roll, height, yaw, dn=None, de=None):
        """Kare k geldi. Odometri artışı (k-1 -> k) ile birlikte. Konumu döndürür."""
        with self.lock:
            assert k == len(self.odo)
            self.odo.append((yaw, dn, de))
            self.job = (k, gray, rgb, pitch, roll, height, yaw)
            self.lock.notify()
        if self.sync:
            self._process(self._take())
        return self._advance_live(k)

    def _advance_live(self, k):
        with self.lock:
            anchor = self.anchor
        if anchor is None:
            return float("nan"), float("nan"), float("nan")
        ak, p, w = anchor
        if ak != self.live_base:                    # yeni ölçüm geldi: oradan yeniden kur
            self.live.p, self.live.w = p.copy(), w.copy()
            self.live.initialized = True
            self.live_base = self.live_k = ak
        for m in range(self.live_k + 1, k + 1):
            yaw, dn, de = self.odo[m]
            self._predict(self.live, yaw, dn, de)
        self.live_k = k
        n_, e_ = self.live.estimate()
        return n_, e_, self.live.spread()

    def _predict(self, pf, yaw, dn, de):
        # seq.predict ile aynı hareket modeli; öğrenilen sapma/ölçek yalnızca okunur
        if dn is not None and np.isfinite(dn):
            pf.predict(*self.seq._rotate_step(float(dn), float(de)))
        else:
            pf.dead_reckon(*self.seq._dr_step(yaw))

    def close(self):
        """Bekleyen eşlemeyi bitirip iş parçacığını durdurur."""
        with self.lock:
            self._stop = True
            self.lock.notify()
        if self.thread is not None:
            self.thread.join()

    # --- eşleme iş parçacığı ---
    def _take(self):
        with self.lock:
            job, self.job = self.job, None
            return job

    def _loop(self):
        while True:
            with self.lock:
                while self.job is None and not self._stop:
                    self.lock.wait()
                if self.job is None:
                    return
            self._process(self._take())

    def _process(self, job):
        k, gray, rgb, pitch, roll, height, yaw = job
        seq = self.seq
        emb = self.embed(rgb)
        if seq.pf.initialized:
            for m in range(self.worker_k + 1, k):   # eşlenmeden geçilen kareler
                seq.predict(*self.odo[m])
                seq.skip()
            _, dn, de = self.odo[k]
            res = seq.step(gray, emb, pitch, roll, height, yaw, dn, de)
        else:
            res = seq.step(gray, emb, pitch, roll, height, yaw)
        self.worker_k = k
        self.results[k] = res
        if res.measured:
            self.last_fix = k
        self.done_at[k] = time.perf_counter()
        if seq.pf.initialized:
            with self.lock:
                self.anchor = (k, seq.pf.p.copy(), seq.pf.w.copy())
