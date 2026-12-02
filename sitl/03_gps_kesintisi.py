"""2.4a: GPS görev ortasında kesiliyor; otopilot GeoAnchor'la görevi bitirip eve dönebiliyor mu?

Kamera simülasyonu yok. GeoAnchor'ın çıktısı yerine, gerçek bir uçuşta ölçülmüş
hata dizisi oynatılır: uçuş 03 ya da 09'un XFeat+LighterGlue koşusundaki
işaretli (kuzey, doğu) hata ve sağlık modelinin σ'sı, SITL'de uçulan yola göre
(veri kümesinde kat edilen mesafe = SITL'de kat edilen mesafe). Eşlemesiz
aralıklar, yeniden çapa atma sıçramaları ve σ'nın büyümesi dizide olduğu gibi.

Kurulum:
  GPS1 = SITL'in simüle GPS'i. GPS2 = GeoAnchor, GPS_INPUT ile (GPS2_TYPE=14),
  her zaman besleniyor ama daha az uydu bildiriyor; GPS1 sağlamken birincil o.
  GPS_AUTO_SWITCH=1 (en iyisini kullan): GPS1 kesilince otopilot kendisi geçer.
  Görev: 1 km kuzeye (GPS var), orada GPS1 kapatılır (SIM_GPS1_ENABLE=0), sonra
  2 km'lik üç ayaklı tarama, RTL ile eve dönüş ve iniş. Hız 15 m/s, 120 m.
  --kaynak yok: GPS2 yok, aynı kesinti; karşılaştırma için.

Başarı: bütün görev noktalarına ulaşıldı ve araç gerçek ev konumunun 30 m
yakınında indi (GeoAnchor'ın uçuş 03 p90 hatası ~20 m).

    python sitl/03_gps_kesintisi.py --kaynak 03
Çıktı: results/sitl_03_<kaynak>.json, results/sitl_03_<kaynak>.npz (iz)
"""
import sys
import json
import time
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np  # noqa: E402
from pymavlink import mavutil  # noqa: E402

from sitl.ortak import Sitl, KonumKaynagi, offset_latlon, dist_m  # noqa: E402
from src.health import HealthMonitor  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOME = (32.3046267, 119.8968847, 0.0, 321.0)
ALT, HIZ = 120.0, 15.0
# (kuzey, doğu) m, evden; ilk nokta GPS'li, sonra kesinti
ROTA = [(1000, 0), (1000, 2000), (1400, 2000), (1400, 0), (1800, 0), (1800, 2000)]
BASARI_M = 30.0


def hata_dizisi(fid: str, bas_orani: float = 0.3):
    """Uçuşun %30'undan başlayan işaretli hata, σ ve yol (m), uçulan yola göre."""
    z = np.load(ROOT / "results" / f"20_flight_{fid}_xfeatlg_ne.npz")
    hm = HealthMonitor()
    sig = np.full(len(z["err"]), np.nan)
    guv = np.ones(len(z["err"]), bool)
    for i in range(len(sig)):
        a = b = None
        if i > 0 and np.isfinite(z["odo_dn"][i - 1]):
            a, b = float(z["odo_dn"][i - 1]), float(z["odo_de"][i - 1])
        if np.all(np.isfinite(z["cov"][i])):
            r = hm.update(z["cov"][i], bool(z["measured"][i]), a, b)
            sig[i], guv[i] = r["sigma_m"], r["guvenilir"]
    dist = z["dist"] - z["dist"][int(bas_orani * len(sig))]
    k = int(bas_orani * len(sig))
    return dist[k:], z["err_ne"][k:], sig[k:], z["measured"][k:], guv[k:]


def hiz_hata_dizisi(fid: str, bas_orani: float = 0.3, pencere_s: float = 0.0):
    """Ölçülmüş odometri hız hatası (m/s, kuzey/doğu): (odometri adımı - gerçek adım) / Δt.

    Kare i-1 -> i adımının hatası kare i'ye yazılır; odometri tutmayan karede NaN.
    pencere_s > 0: kare i'nin hızı, veri zamanında ±pencere_s/2 içindeki odometri hızlarının
    ortalaması; hata = bu ortalama - kare i'nin gerçek hızı (düzgünleştirmenin gecikme hatası dahil).
    σ = bütün uçuştaki |hata|'nın %68'liği (sabit, sAcc olarak gönderilir).
    """
    from src import paths
    from src.flight import load_flight
    d = load_flight(str(paths.FULL), fid).df
    z = np.load(ROOT / "results" / f"20_flight_{fid}_xfeatlg_ne.npz")
    dt = np.diff(d["t_s"].values)
    ev = np.full((len(d), 2), np.nan)
    ev[1:, 0] = (z["odo_dn"] - np.diff(d["north_m"].values)) / dt
    ev[1:, 1] = (z["odo_de"] - np.diff(d["east_m"].values)) / dt
    if pencere_s > 0:
        t = d["t_s"].values
        vo = np.full((len(d), 2), np.nan)
        vo[1:, 0], vo[1:, 1] = z["odo_dn"] / dt, z["odo_de"] / dt
        vg = np.full((len(d), 2), np.nan)              # gerçek hız
        vg[1:, 0] = np.diff(d["north_m"].values) / dt
        vg[1:, 1] = np.diff(d["east_m"].values) / dt
        es = np.full_like(ev, np.nan)
        for i in range(1, len(d)):
            w = (np.abs(t - t[i]) <= pencere_s / 2) & np.isfinite(vo[:, 0])
            if w.any():
                es[i] = vo[w].mean(0) - vg[i]
        ev = es
    mag = np.hypot(*ev.T)
    k = int(bas_orani * len(d))
    return ev[k:], float(np.nanpercentile(mag, 68))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaynak", default="03", help="03, 09 (uçuş hata dizisi) ya da yok")
    ap.add_argument("--bas", type=float, default=0.3,
                    help="hata dizisinin başladığı kare oranı (0,3 = uçuşun %%30'u)")
    ap.add_argument("--hiz", default="ar1", choices=["ar1", "olcum"],
                    help="hız hatası: ar1 (--hiz-oran, τ 20 sn) ya da olcum (uçuşun gerçek odometri hatası)")
    ap.add_argument("--saglik", default="sigma", choices=["sigma", "bayrak"],
                    help="sigma: yalnız hAcc = σ; bayrak: güvenilmez karede fix_type 0 gönderilir")
    ap.add_argument("--hiz-pencere", type=float, default=0.0,
                    help="--hiz olcum ile: odometri hızının kayan ortalama penceresi (sn, veri zamanı)")
    ap.add_argument("--bayrak-n", type=int, default=1,
                    help="--saglik bayrak ile: fix_type 0 için art arda kaç güvenilmez kare")
    ap.add_argument("--vel-gate", type=int, default=0,
                    help="EK3_VEL_I_GATE (varsayılan 500); failsafe'i hız inovasyon oranı ≥ 1,6 tetikliyor")
    ap.add_argument("--kopya", type=int, default=0,
                    help="SITL kopya numarası (paralel koşular için; portlar 10'ar kayar)")
    ap.add_argument("--durgun", type=float, default=0.0,
                    help="m/s; > 0 ise hız hatası min(1, |v|/durgun) ile ölçeklenir (duran araçta ~0)")
    ap.add_argument("--hiz-oran", type=float, default=0.05,
                    help="gönderilen hıza 1σ = oran·|v| gürültü (odometri hızı); 0 = kusursuz hız")
    ap.add_argument("--hizsiz", action="store_true",
                    help="GPS_INPUT'ta yatay hız yok sayılır ve EKF hız kaynağı kapatılır "
                         "(EK3_SRC1_VELXY=0, VELZ=0): EKF yalnız konum görür")
    ap.add_argument("--inis-kapisi", type=float, default=0.0,
                    help="m; > 0 ise son görev noktasından sonra RTL yerine: eve git, GeoAnchor σ'sı bu "
                         "değerin altında değilse evin çevresinde kare tur at (yeni kareler), σ düşünce in")
    ap.add_argument("--tur-kenar", type=float, default=400.0, help="--inis-kapisi turunun kare kenarı (m)")
    ap.add_argument("--tur-max", type=int, default=4, help="--inis-kapisi: en çok kaç tur, sonra yine de in")
    ap.add_argument("--kapi-sure", type=float, default=300.0,
                    help="--inis-kapisi: eve ilk varıştan en çok kaç sim saniyesi sonra yine de in (σ eşik "
                         "çevresinde gidip gelince köşe-ev döngüsü tur sayacını artırmıyordu)")
    ap.add_argument("--kayip-yol", type=float, default=0.0,
                    help="m; > 0 ise σ, --kayip-sigma'nın üstünde art arda bu kadar yol boyunca kalınca GeoAnchor "
                         "kendini kayıp ilan eder: o andan sonra hep fix_type 0 (kilitli), otopilot failsafe'e kalır")
    ap.add_argument("--kayip-sigma", type=float, default=100.0, help="--kayip-yol için σ eşiği (m)")
    a = ap.parse_args()
    ad = a.kaynak if a.bas == 0.3 or a.kaynak == "yok" else f"{a.kaynak}_bas{a.bas:g}"
    if a.hiz_oran != 0.05 and a.kaynak != "yok":
        ad += f"_hiz{a.hiz_oran:g}"
    if a.hiz == "olcum" and a.kaynak != "yok":
        ad += "_hizolcum" + (f"_p{a.hiz_pencere:g}" if a.hiz_pencere > 0 else "")
    if a.saglik == "bayrak" and a.kaynak != "yok":
        ad += "_bayrak" + (f"_n{a.bayrak_n}" if a.bayrak_n > 1 else "")
    if a.vel_gate:
        ad += f"_vg{a.vel_gate}"
    if a.durgun > 0:
        ad += f"_dur{a.durgun:g}"
    if a.hizsiz:
        ad += "_hizsizsrc0"
    if a.inis_kapisi > 0:
        ad += f"_kapi{a.inis_kapisi:g}"
    if a.kayip_yol > 0:
        ad += f"_kayip{a.kayip_yol:g}"
    yok = a.kaynak == "yok"
    prm = {"GPS1_TYPE": 1, "GPS2_TYPE": 0 if yok else 14, "GPS2_DELAY_MS": 200,
           "GPS_AUTO_SWITCH": 1, "EK3_CHECK_SCALE": 500, "WPNAV_SPEED": HIZ * 100}
    if a.vel_gate:
        prm["EK3_VEL_I_GATE"] = a.vel_gate
    if a.hizsiz:
        prm.update({"EK3_SRC1_VELXY": 0, "EK3_SRC1_VELZ": 0})
    hata_fn, hiz_fn, oynatma = None, None, None
    if not yok:
        dist, ene, sig, meas, guv = hata_dizisi(a.kaynak, a.bas)
        # bayrak: kare, kendisiyle biten art arda bayrak_n güvenilmez karenin sonuncusuysa
        art = np.zeros(len(guv), int)
        for i, g in enumerate(guv):
            art[i] = 0 if g else (art[i - 1] + 1 if i else 1)
        bayrak = art >= a.bayrak_n
        # kayıp: σ > kayip_sigma art arda kayip_yol metre; ilk böyle kareden sonra kilitli fix 0
        kayip_i, s0 = len(sig), None
        if a.kayip_yol > 0:
            for i in range(len(sig)):
                if np.isfinite(sig[i]) and sig[i] > a.kayip_sigma:
                    s0 = dist[i] if s0 is None else s0
                    if dist[i] - s0 >= a.kayip_yol:
                        kayip_i = i
                        break
                else:
                    s0 = None
        kayip_an = []      # (duvar sn, yol m): kilidin ilk gönderildiği an

        def hata_fn(t, yol_m):
            i = min(int(np.searchsorted(dist, yol_m)), len(dist) - 1)
            if i >= kayip_i:
                if not kayip_an:
                    kayip_an.append((t, yol_m))
                return (0.0, 0.0, float(sig[i]) if np.isfinite(sig[i]) else 999.0, False, 0)
            dn, de = ene[i]
            if not np.isfinite(dn):
                return (0.0, 0.0, 50.0, True)
            fix = 0 if a.saglik == "bayrak" and bayrak[i] else 3
            return (float(dn), float(de), float(max(sig[i], 1.0)), False, fix)
        if a.hiz == "olcum":
            ev, sv = hiz_hata_dizisi(a.kaynak, a.bas, a.hiz_pencere)
            # Kare i-1 -> i ortalama hız hatası adımın orta noktasına konur, aralar mesafeye göre
            # doğrusal aradeğerlenir (NaN kareler atlanır). Kare başına basamak (6 sn'de 2-4 m/s
            # sıçrama) IMU ile çelişip EKF varyans failsafe'ini tetikliyordu.
            orta = np.r_[dist[0], (dist[:-1] + dist[1:]) / 2]
            iyi = np.isfinite(ev[:, 0])

            def hiz_fn(t, yol_m):
                return (float(np.interp(yol_m, orta[iyi], ev[iyi, 0])),
                        float(np.interp(yol_m, orta[iyi], ev[iyi, 1])), sv)
        oynatma = {"ucus": a.kaynak, "bas_orani": a.bas, "hiz": a.hiz, "saglik": a.saglik,
                   "guvenilmez_orani": float(np.mean(~guv)), "bayrak_n": a.bayrak_n,
                   "fix0_orani": float(np.mean(bayrak)) if a.saglik == "bayrak" else 0.0,
                   "hiz_pencere_s": a.hiz_pencere,
                   "hiz_oran": a.hiz_oran if a.hiz == "ar1" else None, "yol_km": float(dist[-1] / 1000),
                   "hata_medyan_m": float(np.nanmedian(np.hypot(*ene.T))),
                   "hata_p95_m": float(np.nanpercentile(np.hypot(*ene.T), 95)),
                   "esleme_orani": float(np.mean(meas)),
                   "kayip_yol_m": a.kayip_yol or None, "kayip_sigma_m": a.kayip_sigma if a.kayip_yol else None,
                   "kayip_dizi_yol_m": float(dist[kayip_i]) if kayip_i < len(sig) else None}
        if hiz_fn is not None:
            oynatma.update({"hiz_hata_medyan_ms": float(np.nanmedian(np.hypot(*ev.T))),
                            "hiz_sigma_ms": sv, "odometri_yok_orani": float(np.mean(np.isnan(ev[:, 0])))})

    s = Sitl(HOME, speedup=1, params=prm, instance=a.kopya)
    src = None
    out = {"kaynak": a.kaynak, "parametre": prm, "oynatilan_hata": oynatma}
    iz = []            # (t, gerçek lat, lon, ekf lat, lon, kesinti_sonrasi, gps2 gönderilen sigma)
    msgs = []
    try:
        if not yok:
            src = KonumKaynagi("gps_input", gecikme_s=0.2, hata_fn=hata_fn, gps_id=1, uydu=6,
                               hiz_oran=a.hiz_oran, hiz_hata_fn=hiz_fn, durgun_v=a.durgun,
                               hiz_gonder=not a.hizsiz,
                               instance=a.kopya)
        out["ekf_hazir_sn"] = s.wait_ekf_ok(timeout=120)
        wps = [offset_latlon(HOME[0], HOME[1], n, e) + (ALT,) for n, e in ROTA]
        s.upload_mission(wps)
        s.arm_takeoff(ALT, timeout=180)
        s.mode("AUTO")
        reached, truth, ekf = set(), None, None
        kesildi, t_kes, landed, mode_log = False, None, False, []
        ekf_d = []         # (t, hız, yatay konum, dikey konum, pusula varyans oranı, bayraklar)
        # İniş kapısı: (durum, hedef, köşe no, tur sayısı, son komut zamanı); olaylar inis_log'a
        h2 = a.tur_kenar / 2
        koseler = [offset_latlon(HOME[0], HOME[1], n, e) for n, e in
                   [(h2, h2), (h2, -h2), (-h2, -h2), (-h2, h2)]]
        kapi = None
        inis_log = []

        def git(hedef):
            s.m.mav.set_position_target_global_int_send(
                0, s.m.target_system, s.m.target_component,
                mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, 0b110111111000,
                int(hedef[0] * 1e7), int(hedef[1] * 1e7), ALT, 0, 0, 0, 0, 0, 0, 0, 0)

        def kapi_acik():
            h = src._hata
            fix = h[4] if len(h) > 4 else 3
            return (not h[3]) and fix >= 3 and h[2] <= a.inis_kapisi, float(h[2])
        t0 = time.time()
        # Süre sınırı simülasyon saatinde (GLOBAL_POSITION_INT.time_boot_ms): paralel kopyalarda
        # sim saati duvar saatinin gerisinde kalıyor, duvar saatiyle 1800 sn ağır yükte görevi kesiyordu.
        sim0 = sim_t = sim_kes = None
        while (sim_t is None or sim_t - sim0 < 1800) and time.time() - t0 < 5400:
            msg = s.recv(["MISSION_ITEM_REACHED", "GLOBAL_POSITION_INT", "SIMSTATE",
                          "HEARTBEAT", "STATUSTEXT", "EKF_STATUS_REPORT"], 2)
            if msg is None:
                continue
            ty = msg.get_type()
            if ty == "SIMSTATE":
                truth = (msg.lat / 1e7, msg.lng / 1e7)
            elif ty == "GLOBAL_POSITION_INT" and truth is not None:
                ekf = (msg.lat / 1e7, msg.lon / 1e7)
                sim_t = msg.time_boot_ms / 1000.0
                sim0 = sim_t if sim0 is None else sim0
                if kapi is not None and kapi["durum"] != "inis":
                    if time.time() - kapi["t_cmd"] > 10:
                        git(kapi["hedef"])
                        kapi["t_cmd"] = time.time()
                    if dist_m(*ekf, *kapi["hedef"]) < 15:
                        acik, sg = kapi_acik()
                        if kapi["sim0"] is None:     # süre eve ilk varışta başlar (eve bacak ~300 sn)
                            kapi["sim0"] = sim_t
                        zorla = kapi["tur"] >= a.tur_max or sim_t - kapi["sim0"] > a.kapi_sure
                        if kapi["durum"] == "eve" and (acik or zorla):
                            inis_log.append((round(time.time() - t0), "LAND", sg, kapi["tur"]))
                            print(f"  iniş: σ {sg:.0f} m, tur {kapi['tur']}", flush=True)
                            s.m.mav.set_mode_send(s.m.target_system,
                                                  mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 9)
                            kapi["durum"] = "inis"
                        elif acik or zorla:          # turdayken σ düştü: eve
                            inis_log.append((round(time.time() - t0), "eve", sg, kapi["tur"]))
                            kapi.update(durum="eve", hedef=HOME[:2], t_cmd=0.0)
                        else:                        # sonraki köşe
                            if kapi["durum"] == "tur":
                                kapi["kose"] += 1
                                if kapi["kose"] % 4 == 0:
                                    kapi["tur"] += 1
                            inis_log.append((round(time.time() - t0), f"kose{kapi['kose'] % 4}", sg,
                                             kapi["tur"]))
                            kapi.update(durum="tur", hedef=koseler[kapi["kose"] % 4], t_cmd=0.0)
                iz.append((time.time() - t0, *truth, *ekf, kesildi, msg.relative_alt / 1000))
            elif ty == "EKF_STATUS_REPORT":
                ekf_d.append((time.time() - t0, msg.velocity_variance, msg.pos_horiz_variance,
                              msg.pos_vert_variance, msg.compass_variance, msg.flags))
            elif ty == "MISSION_ITEM_REACHED":
                if msg.seq not in reached:
                    print(f"  görev noktası {msg.seq} ({time.time() - t0:.0f} sn)", flush=True)
                reached.add(msg.seq)
                if a.inis_kapisi > 0 and src is not None and msg.seq == len(wps) and kapi is None:
                    s.mode("GUIDED")
                    kapi = {"durum": "eve", "hedef": HOME[:2], "kose": 0, "tur": 0, "t_cmd": 0.0,
                            "sim0": None}
                if msg.seq == 1 and not kesildi:
                    s.set_param("SIM_GPS1_ENABLE", 0)
                    kesildi, t_kes, sim_kes = True, time.time() - t0, sim_t
                    print(f"  GPS1 kesildi ({t_kes:.0f} sn)", flush=True)
            elif ty == "STATUSTEXT":
                msgs.append((round(time.time() - t0), msg.text))
                if kesildi:
                    print(f"  [{time.time() - t0:.0f}] {msg.text}", flush=True)
            elif ty == "HEARTBEAT" and msg.type == mavutil.mavlink.MAV_TYPE_QUADROTOR:
                if not mode_log or mode_log[-1][1] != msg.custom_mode:
                    mode_log.append((round(time.time() - t0), msg.custom_mode))
                if kesildi and not msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED:
                    landed = True
                    break
            if yok and kesildi and sim_t is not None and sim_kes is not None and sim_t - sim_kes > 600:
                break
        A = np.array([r[:6] for r in iz], float)
        e = np.array([dist_m(r[1], r[2], r[3], r[4]) for r in iz])
        after = A[:, 5] > 0
        land_d = dist_m(HOME[0], HOME[1], *truth)
        D = np.array(ekf_d, float).reshape(-1, 6)
        # failsafe'ten (LAND, mod 9) önceki 10 sn'de her varyans oranının en büyüğü; eşik FS_EKF_THRESH 0,8
        t_fs = next((t for t, m in mode_log if m == 9), None)
        w = (D[:, 0] >= t_fs - 10) & (D[:, 0] <= t_fs) if t_fs is not None else D[:, 0] > (t_kes or 0)
        ekf_ozet = ({k: float(D[w, j].max()) for j, k in enumerate(["hiz", "konum_yatay", "konum_dikey",
                                                                     "pusula"], 1)} if w.any() else None)
        out.update({
            "sim_saat_orani_min": src.sim_oran_min if src is not None else None,
            "gps_kesildi_sn": t_kes, "sim_sure_sn": (sim_t - sim0) if sim0 is not None else None, "ulasilan": sorted(reached), "gorev_noktasi": len(wps),
            "indi_ve_disarm": landed, "inis_eve_uzaklik_m": land_d,
            "kesinti_sonrasi_ekf_hata_medyan_m": float(np.median(e[after])) if after.any() else None,
            "kesinti_sonrasi_ekf_hata_p95_m": float(np.percentile(e[after], 95)) if after.any() else None,
            "kesinti_sonrasi_ekf_hata_max_m": float(np.max(e[after])) if after.any() else None,
            "kesinti_sonrasi_yol_km": float(sum(dist_m(*A[i - 1, 1:3], *A[i, 1:3])
                                                for i in range(1, len(A)) if A[i, 5]) / 1000),
            "mod_gecmisi": mode_log, "inis_kapisi_m": a.inis_kapisi or None, "inis_log": inis_log,
            "kayip_ilan": ({"duvar_sn": round(kayip_an[0][0], 1), "yol_m": round(kayip_an[0][1])}
                           if not yok and kayip_an else None),
            "ekf_varyans_max": ekf_ozet, "ekf_varyans_pencere": "failsafe oncesi 10 sn" if t_fs else "kesinti sonrasi", "statustext": msgs[-40:],
            "basarili": bool(landed and len(reached) >= len(wps) and land_d < BASARI_M)})
        np.savez(ROOT / "results" / f"sitl_03_{ad}.npz", iz=A, ekf_hata=e, ekf_durum=D)
    finally:
        if src is not None:
            src.close()
        s.close()
    print(json.dumps({k: v for k, v in out.items() if k not in ("statustext", "parametre",
                                                                  "mod_gecmisi")},
                     ensure_ascii=False, indent=1))
    (ROOT / "results" / f"sitl_03_{ad}.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
