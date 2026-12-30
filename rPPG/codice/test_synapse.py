#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SYNAPSE - test automatici su segnali SINTETICI controllati (FAST 2027) - v5.0

Esecuzione:   python test_synapse.py
Nessun test usa webcam, pulsossimetro o dati di persone reali: tutti i segnali sono
generati qui, con valori veri noti, per verificare che il codice faccia cio' che dichiara.
Un test superato NON equivale a una validazione su persone.
"""

from __future__ import annotations

import csv
import io
import math
import os
import platform
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import synapse_mvp as sm  # noqa: E402
import synapse_analisi_statistica as sa  # noqa: E402

RNG_SEED = 12345


# ------------------------------------------------------------------------------
# Generatore di segnale rPPG sintetico
# ------------------------------------------------------------------------------
def beat_train(duration_s, hr_bpm=72.0, rmssd_ms=40.0, rng=None, t0=0.0):
    """Tempi dei battiti con HR media e RMSSD noti (RR = media + rumore bianco)."""
    rng = rng or np.random.default_rng(RNG_SEED)
    sd = rmssd_ms / 1000.0 / math.sqrt(2.0)
    t, beats = t0, []
    while t < t0 + duration_s + 2:
        t += max(0.35, rng.normal(60.0 / hr_bpm, sd))
        beats.append(t)
    return np.array(beats)


def pulse_from_beats(t, beats, width_s=0.12):
    """Onda di polso: impulso gaussiano asimmetrico a ogni battito (picco = battito)."""
    x = np.zeros_like(t)
    for b in beats:
        dt = t - b
        x += np.exp(-0.5 * (dt / width_s) ** 2) * (dt < 0) + np.exp(-0.5 * (dt / (2.2 * width_s)) ** 2) * (dt >= 0)
    return x - x.mean()


def synthetic_rgb(duration_s, hr_bpm=72.0, rmssd_ms=40.0, fps=30.0, noise=0.0006, seed=RNG_SEED,
                  flicker=0.0, drop_frames=True):
    """Media RGB della ROI con polso noto, rumore, deriva di luce e frame irregolari.

    Restituisce (t_frame, rgb (N,3) in ordine R,G,B, tempi veri dei battiti).
    """
    rng = np.random.default_rng(seed)
    n = int(duration_s * fps)
    t = np.arange(n) / fps + rng.normal(0, 0.004, n)          # jitter di 4 ms
    t = np.sort(t)
    if drop_frames:
        keep = rng.random(n) > 0.02                           # 2% di frame persi
        t = t[keep]
    beats = beat_train(duration_s, hr_bpm, rmssd_ms, rng)
    p = pulse_from_beats(t, beats)
    p = p / np.max(np.abs(p))
    dc = np.array([150.0, 110.0, 90.0])
    pulse_dir = np.array([0.33, 0.77, 0.53])                  # firma cromatica del sangue
    drift = 1.0 + 0.01 * np.sin(2 * np.pi * 0.05 * t)         # deriva lenta della luce
    flick = 1.0 + flicker * np.sin(2 * np.pi * 0.7 * t)
    amp = 0.004
    rgb = dc[None, :] * (drift * flick)[:, None] * (1.0 + amp * p[:, None] * pulse_dir[None, :])
    rgb += rng.normal(0, noise * dc, size=rgb.shape)
    return t, rgb, beats


def true_hr(beats, a, b):
    sel = (beats > a) & (beats <= b)
    return 60.0 / np.mean(np.diff(beats[sel]))


def true_rmssd(beats, a, b):
    sel = (beats > a) & (beats <= b)
    rr = np.diff(beats[sel])
    return float(np.sqrt(np.mean(np.diff(rr) ** 2)) * 1000.0)


# ------------------------------------------------------------------------------
class TestFiltroESpettro(unittest.TestCase):
    def test_bandpass_sos_ordine_e_risposta(self):
        from scipy import signal
        sos = sm.design_bandpass(30.0)
        self.assertEqual(sos.shape, (2, 6), "butter(2) passa-banda = 2 sezioni SOS")
        w, h = signal.sosfreqz(sos, worN=[0.2, 1.2, 6.0], fs=30.0)
        g = 20 * np.log10(np.abs(h) ** 2)   # sosfiltfilt applica il filtro due volte
        print(f"\n  Guadagno sosfiltfilt: 0,2 Hz {g[0]:.1f} dB | 1,2 Hz {g[1]:.2f} dB | 6 Hz {g[2]:.1f} dB")
        self.assertGreater(g[1], -1.0)
        self.assertLess(g[0], -15.0)
        self.assertLess(g[2], -10.0)

    def test_hr_72bpm_finestra_pulita(self):
        t, rgb, beats = synthetic_rgb(30.0)
        sel = (t >= 10) & (t < 25)
        mot = np.full(450, 0.004)
        res = sm.analyze_hr_window(t[sel], rgb[sel], mot)
        ref = true_hr(beats, t[sel][0], t[sel][-1])
        print(f"\n  Finestra pulita 15 s: HR stimata {res['hr_bpm']:.2f} bpm, vera {ref:.2f} bpm, "
              f"errore {res['hr_bpm'] - ref:+.2f} bpm | SNR {res['snr_db']:.1f} dB | "
              f"SQI {res['sqi']:.2f} (moto {res['s_motion']:.2f}, luce {res['s_luma']:.2f}, "
              f"SNR {res['s_snr']:.2f}) | fs_eff {res['fs_eff']:.2f} Hz | valida {res['valid']}")
        self.assertTrue(res["valid"])
        self.assertLess(abs(res["hr_bpm"] - ref), 1.5)

    def test_hr_su_intervallo_di_frequenze(self):
        """HR vere da 50 a 120 bpm: ogni finestra ACCETTATA dall'SQI ha errore < 1,5 bpm.

        Documenta anche un limite: con variabilita' battito-battito fissa in ms, a HR alte il
        picco spettrale si allarga oltre il template di +/-0,1 Hz, l'SNR scende e la finestra
        viene scartata (a 120 bpm la stima e' errata ma l'SQI la rifiuta).
        """
        out = []
        for hr in (50.0, 65.0, 80.0, 95.0, 110.0, 120.0):
            t, rgb, beats = synthetic_rgb(30.0, hr_bpm=hr, seed=int(hr))
            sel = (t >= 10) & (t < 25)
            res = sm.analyze_hr_window(t[sel], rgb[sel], np.full(450, 0.004))
            ref = true_hr(beats, t[sel][0], t[sel][-1])
            out.append((ref, res["hr_bpm"], res["snr_db"], res["valid"]))
            if res["valid"]:
                self.assertLess(abs(res["hr_bpm"] - ref), 1.5)
        print("\n  " + "\n  ".join(f"vera {r:6.1f} -> stimata {e:6.1f} bpm | SNR {s:+5.1f} dB | "
                                   f"{'valida' if v else 'SCARTATA'}" for r, e, s, v in out))
        self.assertTrue(all(v for r, e, s, v in out if r < 100))

    def test_hr_con_rumore_alto_snr_marginale(self):
        """Stesso polso con rumore crescente: si documenta come cala l'SNR."""
        out = []
        for noise in (0.0006, 0.0015, 0.003):
            t, rgb, beats = synthetic_rgb(30.0, noise=noise, seed=31)
            sel = (t >= 10) & (t < 25)
            res = sm.analyze_hr_window(t[sel], rgb[sel], np.full(450, 0.004))
            ref = true_hr(beats, t[sel][0], t[sel][-1])
            out.append(f"rumore {noise * 100:.2f}% -> SNR {res['snr_db']:+.1f} dB, "
                       f"errore HR {res['hr_bpm'] - ref:+.2f} bpm, valida {res['valid']}")
        print("\n  " + "\n  ".join(out))

    def test_snr_de_haan_separa_segnale_e_rumore(self):
        fs = 30.0
        tt = np.arange(0, 15, 1 / fs)
        rng = np.random.default_rng(1)
        clean = np.sin(2 * np.pi * 1.2 * tt) + 0.3 * np.sin(2 * np.pi * 2.4 * tt) + 0.2 * rng.normal(size=len(tt))
        noisy = 0.2 * np.sin(2 * np.pi * 1.2 * tt) + rng.normal(size=len(tt))
        s_clean = sm.snr_de_haan(clean, fs, 1.2)
        s_noisy = sm.snr_de_haan(noisy, fs, 1.2)
        print(f"\n  SNR de Haan: segnale pulito {s_clean:.1f} dB | rumoroso {s_noisy:.1f} dB")
        self.assertGreater(s_clean, 5.0)
        self.assertLess(s_noisy, 0.0)


class TestSQI(unittest.TestCase):
    def test_minimo_dei_sottoindici(self):
        sq = sm.compute_sqi(0.001, 0.001, 20.0)
        self.assertAlmostEqual(sq["sqi"], min(sq["s_motion"], sq["s_luma"], sq["s_snr"]))
        at_limit = sm.compute_sqi(sm.MAX_MOTION_IOD, 0.0, 30.0)
        self.assertAlmostEqual(at_limit["s_motion"], 0.5)
        self.assertAlmostEqual(at_limit["sqi"], 0.5)
        bad = sm.compute_sqi(0.0, 0.0, sm.MIN_SNR_DB - 3.0)
        print(f"\n  SQI: ideale {sq['sqi']:.2f} | moto al limite {at_limit['sqi']:.2f} | "
              f"SNR 3 dB sotto la soglia {bad['sqi']:.2f}")
        self.assertLess(bad["sqi"], sm.SQI_THRESHOLD)

    def test_artefatto_da_movimento_invalida(self):
        t, rgb, _ = synthetic_rgb(30.0)
        sel = (t >= 10) & (t < 25)
        rgb_m = rgb[sel].copy()
        rgb_m[200:230] *= 1.03
        res = sm.analyze_hr_window(t[sel], rgb_m, np.full(450, 0.10))
        print(f"\n  Artefatto da movimento: SQI {res['sqi']:.2f}, s_motion {res['s_motion']:.2f}, "
              f"valida {res['valid']}, motivo '{res['motivo']}'")
        self.assertFalse(res["valid"])
        self.assertIn("movimento", res["motivo"])

    def test_luce_instabile_invalida(self):
        t, rgb, _ = synthetic_rgb(30.0, flicker=0.15)
        sel = (t >= 10) & (t < 25)
        res = sm.analyze_hr_window(t[sel], rgb[sel], np.full(450, 0.004))
        print(f"\n  Luce instabile (+/-15%): luma_std_ratio {res['luma_std_ratio']:.3f}, "
              f"s_luma {res['s_luma']:.2f}, valida {res['valid']}, motivo '{res['motivo']}'")
        self.assertFalse(res["valid"])
        self.assertIn("luce", res["motivo"])

    def test_solo_rumore_invalida(self):
        rng = np.random.default_rng(7)
        t = np.arange(0, 15, 1 / 30)
        rgb = np.array([150.0, 110.0, 90.0]) * (1 + rng.normal(0, 0.003, (len(t), 3)))
        res = sm.analyze_hr_window(t, rgb, np.full(450, 0.004))
        print(f"\n  Solo rumore: SNR {res['snr_db']:.1f} dB, s_snr {res['s_snr']:.2f}, valida {res['valid']}")
        self.assertFalse(res["valid"])

    def test_buco_tra_frame_invalida(self):
        t, rgb, _ = synthetic_rgb(30.0, drop_frames=False)
        sel = (t >= 10) & (t < 25)
        tt, cc = t[sel], rgb[sel]
        gap = (tt > 17) & (tt < 17.5)
        res = sm.analyze_hr_window(tt[~gap], cc[~gap], np.full(450, 0.004))
        print(f"\n  Buco di 0,5 s senza volto: max_gap {res['max_gap_s']:.2f} s, valida {res['valid']}")
        self.assertFalse(res["valid"])


class TestPRVEsplorativa(unittest.TestCase):
    def test_nessuna_concatenazione_con_battito_mancato(self):
        rng = np.random.default_rng(3)
        beats = beat_train(60.0, 72.0, 40.0, rng)
        truth = true_rmssd(beats, 0, 61)
        missed = np.delete(beats, [20, 45])
        extra = np.sort(np.append(missed, missed[60] + 0.2))
        safe = sm.ibi_metrics_safe(extra)
        ibi = np.diff(extra)
        naive = float(np.sqrt(np.mean(np.diff(ibi) ** 2)) * 1000)
        print(f"\n  RMSSD vero {truth:.1f} ms | regola sicura {safe['rmssd_ms']:.1f} ms | "
              f"senza pulizia {naive:.1f} ms")
        self.assertLess(abs(safe["rmssd_ms"] - truth) / truth, 0.15)
        self.assertGreater(naive, 3 * truth)

    def test_prv_gonfiata_dal_rumore(self):
        """Senza rumore la pipeline ricostruisce l'RMSSD; con rumore lo sovrastima."""
        lines, est = [], []
        for noise in (0.0, 0.0002, 0.0006):
            t, rgb, beats = synthetic_rgb(70.0, rmssd_ms=40.0, seed=99, noise=noise)
            sel = (t >= 5) & (t < 65)
            m = sm.analyze_prv_window(t[sel], rgb[sel])
            truth = true_rmssd(beats, t[sel][0] + 1, t[sel][-1] - 1)
            est.append(m["rmssd_ms"])
            lines.append(f"rumore {noise * 100:.2f}%: RMSSD_PRV {m['rmssd_ms']:.1f} ms vs vero {truth:.1f} ms")
        print("\n  PRV esplorativa su 60 s:\n  " + "\n  ".join(lines))
        self.assertLess(abs(est[0] - truth) / truth, 0.15)
        self.assertGreater(est[2], est[1])
        self.assertGreater(est[1], est[0])


class TestGeometria(unittest.TestCase):
    def test_movimento_normalizzato_su_iod(self):
        rng = np.random.default_rng(5)
        xy = rng.uniform(200, 400, (468, 2))
        xy[33], xy[133] = (250, 300), (280, 300)
        xy[362], xy[263] = (320, 300), (350, 300)
        iod = sm.interocular_distance(xy)
        shift = np.array([3.0, 4.0])
        m1 = sm.normalized_motion(sm.roi_centroid(xy), sm.roi_centroid(xy + shift), iod)
        xy2 = xy * 2.0
        m2 = sm.normalized_motion(sm.roi_centroid(xy2), sm.roi_centroid(xy2 + 2 * shift),
                                  sm.interocular_distance(xy2))
        print(f"\n  IOD {iod:.1f} px | moto normalizzato {m1:.4f} vs {m2:.4f} a scala doppia")
        self.assertAlmostEqual(iod, 70.0)
        self.assertAlmostEqual(m1, m2)


class TestProtocolloELetture(unittest.TestCase):
    def test_istanti_e_fasi(self):
        marks = sm.reading_marks()
        print(f"\n  Letture previste (s): {marks.astype(int).tolist()}")
        self.assertEqual(marks.tolist(), [60, 90, 120, 150, 180, 210, 240, 270, 300])
        self.assertEqual(sm.protocol_phase(None), "PREPARAZIONE")
        self.assertEqual(sm.protocol_phase(59.9), "STABILIZZAZIONE")
        self.assertEqual(sm.protocol_phase(60.0), "MISURA")
        self.assertEqual(sm.protocol_phase(300.3), "MISURA")
        self.assertEqual(sm.protocol_phase(301.0), "FINE")

    def test_inserimento_da_tastiera(self):
        e = sm.ManualEntry()
        for k in b"7a2":
            self.assertIsNone(e.feed(k))          # la lettera viene ignorata
        self.assertEqual(e.buffer, "72")
        self.assertEqual(e.feed(13), ("valore", 72.0))
        for k in b"1234":
            e.feed(k)
        self.assertEqual(e.buffer, "123")         # massimo 3 cifre
        e.feed(8)
        self.assertEqual(e.buffer, "12")          # Backspace
        kind, msg = e.feed(13)
        self.assertEqual(kind, "errore")          # 12 bpm fuori intervallo
        self.assertEqual(e.feed(13)[0], "errore")  # Invio senza numero
        e.feed(ord("9"))
        e.feed(27)
        self.assertEqual(e.buffer, "")            # Esc
        print(f"\n  Tastiera: '7a2'+Invio -> 72 | 4 cifre -> 3 | 12 bpm -> errore ({msg})")

    def test_registro_letture(self):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=sm.ReadingLog.COLUMNS)
        w.writeheader()
        log = sm.ReadingLog(w, "S01", "20270105_093000")
        self.assertIsNone(log.commit(70, 30.0))          # nessuna lettura richiesta a 30 s
        self.assertEqual(log.awaiting(61.0), 0)
        self.assertEqual(log.commit(71, 63.5), 0)        # lettura 1
        self.assertIsNone(log.awaiting(65.0))            # gia' inserita
        self.assertEqual(log.commit(73, 70.0), 0)        # correzione entro 20 s
        self.assertIsNone(log.commit(74, 85.0))          # troppo tardi (25 s dopo l'avviso)
        self.assertEqual(log.commit(75, 92.0), 1)        # lettura 2
        self.assertAlmostEqual(log.seconds_to_next(100.0), 20.0)
        missing = log.close(130.0)
        rows = list(csv.DictReader(io.StringIO(buf.getvalue())))
        notes = [r["nota"] for r in rows]
        print(f"\n  Registro: {len(rows)} righe, note {sorted(set(notes))}, mancanti {missing}")
        self.assertEqual(missing, 7)
        self.assertEqual(notes.count("correzione"), 1)
        self.assertEqual(notes.count("non inserita"), 1)                       # 120 s
        self.assertEqual(notes.count("non raggiunta (sessione chiusa prima)"), 6)
        self.assertEqual(rows[0]["elapsed_s"], "60.0")
        self.assertEqual(rows[0]["ritardo_s"], "3.5")

    def test_hr_nascosta_durante_la_misura(self):
        res = {"valid": True, "hr_bpm": 71.3, "motivo": ""}
        txt_hidden, _ = sm.status_text("MISURA", res, show_hr=False)
        txt_shown, _ = sm.status_text("MISURA", res, show_hr=True)
        txt_bad, _ = sm.status_text("MISURA", {"valid": False, "hr_bpm": 71.3, "motivo": "luce"}, False)
        txt_prep, _ = sm.status_text("PREPARAZIONE", res, show_hr=False)
        print(f"\n  Stato in MISURA: '{txt_hidden}' | in PREPARAZIONE: '{txt_prep}' | "
              f"con --mostra-hr: '{txt_shown}' | scarto: '{txt_bad}'")
        self.assertNotIn("71", txt_hidden)
        self.assertNotIn("71", txt_prep)
        self.assertIn("71.3", txt_shown)
        self.assertIn("luce", txt_bad)


class FakeCap:
    def __init__(self, mode):
        self.mode, self.props = mode, {}

    def set(self, prop, value):
        if self.mode == "raise":
            raise RuntimeError("driver non supporta")
        if self.mode == "reject":
            return False
        self.props[prop] = value
        return True

    def get(self, prop):
        return self.props.get(prop, -1.0)


class TestWebcamECsv(unittest.TestCase):
    def test_configurazione_webcam_e_fallback(self):
        import logging
        sm._setup_logging()
        logging.getLogger("synapse").setLevel(logging.CRITICAL)
        ok = sm.configure_camera(FakeCap("ok"))
        rej = sm.configure_camera(FakeCap("reject"))
        exc = sm.configure_camera(FakeCap("raise"))
        logging.getLogger("synapse").setLevel(logging.INFO)
        print(f"\n  Webcam che accetta: {[k for k, v in ok.items() if v['accettato']]}")
        print(f"  Webcam che rifiuta: {[k for k, v in rej.items() if not v['accettato']]}")
        self.assertTrue(all(v["accettato"] for v in ok.values()))
        self.assertTrue(all(not v["accettato"] for v in rej.values()))
        self.assertTrue(all("eccezione" in v["nota"] for v in exc.values()))

    def test_sessione_scrive_csv_e_si_abbina_alle_letture(self):
        """Sessione sintetica di 75 s + una lettura a 60 s: abbinamento nella stessa sessione."""
        t, rgb, beats = synthetic_rgb(75.0, seed=21)
        with tempfile.TemporaryDirectory() as td:
            ses = "20270105_093000"
            with open(os.path.join(td, f"synapse_mvp_TEST_{ses}.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=sm.CSV_COLUMNS)
                w.writeheader()
                sess = sm.Session(w, "TEST", ses)
                c = np.array([300.0, 300.0])
                for ti, ci in zip(t, rgb):
                    sess.fase = sm.protocol_phase(ti)
                    sess.add_frame(ti, ci, c, 70.0)
                    sess.maybe_write_row(ti, 1_800_000_000.0 + ti, ti)
            ref = true_hr(beats, 45.0, 60.0)
            with open(os.path.join(td, f"riferimento_manuale_TEST_{ses}.csv"), "w", newline="",
                      encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=sm.ReadingLog.COLUMNS)
                w.writeheader()
                log = sm.ReadingLog(w, "TEST", ses)
                log.commit(round(ref), 64.0)
                log.close(75.0)
            web = sa.load_webcam(td)
            man = sa.load_manual(td)
            pairs, notes = sa.build_pairs(web, man)
            rows = web.sort_values("elapsed_s")
            valid = rows[rows["valid_flag"] == 1]
            errs = [abs(r.hr_bpm - true_hr(beats, r.elapsed_s - 15, r.elapsed_s)) for r in valid.itertuples()]
            print(f"\n  Sessione sintetica 75 s: {len(rows)} righe, {len(valid)} valide, MAE {np.mean(errs):.2f} bpm, "
                  f"fasi {sorted(rows['fase'].unique())}")
            print(f"  Lettura a 60 s: rif. {round(ref)} bpm, webcam {pairs['hr_bpm'].iloc[0]:.2f} bpm, "
                  f"valida {pairs['valid_flag'].iloc[0]} | letture nel file {len(man)} (8 mancanti)")
            print(f"  Esempio timestamp: {web['timestamp_iso'].iloc[-1]} | sessione '{web['sessione'].iloc[0]}'")
            self.assertRegex(web["timestamp_iso"].iloc[-1], r"\.\d{3}$")
            self.assertEqual(len(pairs), 1)
            self.assertEqual(notes, [])
            self.assertEqual(len(man), 9)
            self.assertLess(np.mean(errs), 2.0)
            self.assertLess(abs(pairs["hr_bpm"].iloc[0] - ref), 2.0)

    def test_ground_truth_ubfc_due_formati(self):
        with tempfile.TemporaryDirectory() as td:
            p2 = os.path.join(td, "ground_truth.txt")
            tt = np.arange(0, 10, 0.5)
            np.savetxt(p2, np.vstack([np.sin(tt), 70 + tt, tt]))
            p1 = os.path.join(td, "gtdump.xmp")
            np.savetxt(p1, np.column_stack([tt * 1000, 80 + tt, 98 + 0 * tt, np.cos(tt)]), delimiter=",")
            t2, h2 = sm.load_ubfc_ground_truth(p2)
            t1, h1 = sm.load_ubfc_ground_truth(p1)
            self.assertAlmostEqual(sm.reference_hr_in_window(t2, h2, 2.0, 4.0), 73.0)
            self.assertAlmostEqual(sm.reference_hr_in_window(t1, h1, 2.0, 4.0), 83.0)


class TestStatistica(unittest.TestCase):
    def test_bland_altman_2007_si_riduce_al_classico(self):
        rng = np.random.default_rng(9)
        d = rng.normal(1.0, 2.0, 20)
        bias, sd, lo, hi = sa.bland_altman_repeated(d, np.arange(20))
        self.assertAlmostEqual(sd, np.std(d, ddof=1), places=6)
        subj = np.repeat(np.arange(10), 5)
        d_rep = np.repeat(rng.normal(0, 2.0, 10), 5) + rng.normal(0, 1.0, 50)
        _, sd_rep, _, _ = sa.bland_altman_repeated(d_rep, subj)
        print(f"\n  BA 2007: 1 misura/soggetto SD {sd:.3f} = SD classica {np.std(d, ddof=1):.3f} | "
              f"misure ripetute SD {sd_rep:.3f} (vera ~{math.sqrt(4 + 1):.3f})")
        self.assertGreater(sd_rep, 1.5)

    def test_bootstrap_per_soggetto(self):
        rng = np.random.default_rng(4)
        subj = np.repeat(np.arange(12), 8)
        d = np.repeat(rng.normal(0.5, 1.5, 12), 8) + rng.normal(0, 2.0, len(subj))
        ci1 = sa.cluster_bootstrap(d, subj)
        ci2 = sa.cluster_bootstrap(d, subj)
        mae = np.mean(np.abs(d))
        print(f"\n  Bootstrap per soggetto: MAE {mae:.2f} IC95 [{ci1['MAE'][0]:.2f}; {ci1['MAE'][1]:.2f}] | "
              f"bias {d.mean():+.2f} IC95 [{ci1['bias'][0]:+.2f}; {ci1['bias'][1]:+.2f}]")
        self.assertEqual(ci1, ci2)                         # riproducibile (seme fisso)
        self.assertLess(ci1["MAE"][0], mae)
        self.assertGreater(ci1["MAE"][1], mae)
        self.assertIn("SODDISFATTO", sa.criterion_verdict(2.0, 3.0))
        self.assertIn("NON DIMOSTRATO", sa.criterion_verdict(4.5, 6.0))
        self.assertIn("NON SODDISFATTO", sa.criterion_verdict(6.0, 7.0))

    def test_pipeline_completa_su_dataset_sintetico(self):
        with tempfile.TemporaryDirectory() as td:
            out = io.StringIO()
            with redirect_stdout(out):
                sa.main(["demo", "--out", td])
            text = out.getvalue()
            print("\n" + text.rstrip())
            vdir = os.path.join(td, "validazione")
            figs = sorted(f for f in os.listdir(vdir) if f.endswith(".png"))
            print(f"  Grafici generati ({len(figs)}): {', '.join(figs)}")
            self.assertEqual(len(figs), 6)
            self.assertIn(sa.SYNTH_LABEL, text)
            pairs = sa.pd.read_csv(os.path.join(vdir, "coppie_letture_webcam.csv"), dtype={"sessione": str})
            sessions = sa.pd.read_csv(os.path.join(vdir, "sessioni_incluse_escluse.csv"), dtype={"sessione": str})
            cov = sa.pd.read_csv(os.path.join(vdir, "letture_per_soggetto.csv"))
            valid = pairs[pairs["valid_flag"] == 1]
            print(f"  Bias ricostruito {valid['diff'].mean():+.2f} bpm (inserito +0,80) | "
                  f"S03 sessione analizzata {pairs.loc[pairs.participant_id == 'S03', 'sessione'].iloc[0]} | "
                  f"S05 letture inserite {int(cov.loc[cov.participant_id == 'S05', 'letture_inserite'].iloc[0])}/9")
            self.assertLess(abs(valid["diff"].mean() - 0.8), 0.5)
            self.assertEqual(pairs["participant_id"].nunique(), 12)
            self.assertNotIn("20270104_101500", set(pairs["sessione"]))
            self.assertIn("esclusa", sessions.loc[sessions.sessione == "20270104_101500", "esito"].iloc[0])
            self.assertEqual(int(cov.loc[cov.participant_id == "S05", "letture_inserite"].iloc[0]), 8)
            self.assertEqual(len(pairs), 12 * 9 - 1)


if __name__ == "__main__":
    import cv2
    import matplotlib
    import mediapipe
    import pandas
    import scipy
    print("=" * 78)
    print("SYNAPSE v5 - TEST SU SEGNALI SINTETICI")
    print(f"Python {platform.python_version()} | {platform.platform()}")
    print(f"numpy {np.__version__} | scipy {scipy.__version__} | pandas {pandas.__version__} | "
          f"matplotlib {matplotlib.__version__}")
    print(f"opencv {cv2.__version__} | mediapipe {mediapipe.__version__}")
    print("=" * 78)
    unittest.main(verbosity=2)
