#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SYNAPSE MVP v5.0 - prototipo di ricerca per il concorso FAST "I giovani e le scienze" 2027
==========================================================================================

AVVERTENZA: SYNAPSE e' un prototipo esplorativo di ricerca. NON e' un dispositivo medico,
non fa diagnosi e non rileva emozioni, stati mentali o menzogne. L'unica metrica che il
progetto si propone di validare e' la frequenza cardiaca (HR) media a riposo, confrontata
con un pulsossimetro da dito letto a mano.

Pipeline (una finestra ogni secondo):
 1. MediaPipe Face Mesh (468 landmark) -> ROI fronte + guance (esclusa l'area periorale).
 2. Media RGB della ROI per frame, con timestamp reali (time.monotonic + time.time).
 3. Ricampionamento uniforme a 30 Hz sui timestamp reali (le webcam hanno fps irregolari).
 4. POS (Wang et al. 2017) con overlap-add su finestre da 1,6 s.
 5. Butterworth passa-banda 0,7-3,5 Hz di ordine 2, in forma SOS, a fase zero (sosfiltfilt).
 6. HR dal picco spettrale di Welch (finestra 15 s) con interpolazione parabolica.
 7. SNR spettrale secondo de Haan e Jeanne (2013): potenza attorno alla fondamentale e alla
    seconda armonica rispetto al resto della banda cardiaca.
 8. SQI = minimo dei sotto-indici (movimento normalizzato sulla distanza interoculare,
    stabilita' della luminanza, SNR). Una sola criticita' invalida la finestra.
 9. ESPLORATIVO, NON VALIDATO: RMSSD_PRV / SDNN_PRV su finestra di 60 s. Gli IBI si
    calcolano su TUTTI i picchi (nessun battito rimosso prima di np.diff) e le differenze
    successive usano solo coppie di IBI adiacenti entrambi validi.
10. Protocollo di validazione a tempo: dopo il tasto 's' partono 60 s di stabilizzazione
    e 240 s di misura. Ogni 30 s (da 60 s a 300 s: 9 letture) il programma chiede di
    leggere il pulsossimetro; l'operatore digita il valore e preme Invio. Le letture vanno
    in riferimento_manuale_<ID>_<sessione>.csv, legato al CSV della webcam dalla colonna
    'sessione'. La HR della webcam NON viene mai mostrata a schermo (salvo
    --mostra-hr), per non condizionare chi legge il pulsossimetro.
11. CSV con timestamp ISO al millisecondo, t_unix_s ed elapsed_s (secondi dal tasto 's').

Modalita':
    python synapse_mvp.py --id S01                          (webcam, sessione di validazione)
    python synapse_mvp.py --id S01 --impostazioni-driver    (apre la finestra del driver webcam)
    python synapse_mvp.py --video vid.avi --gt ground_truth.txt --id UBFC_s01 --no-gui
                                                            (Piano B: video UBFC-rPPG offline)

Tasti durante la sessione webcam:
    s           = inizia il protocollo (stabilizzazione + misura)
    cifre+Invio = inserisce la lettura del pulsossimetro richiesta a schermo
    Backspace   = cancella l'ultima cifra;  Esc = cancella il numero digitato
    m           = inserisce un marcatore nel CSV (es. movimento, rumore, persona che entra)
    q           = termina e chiude i file

Requisiti: vedere requirements.txt (Python 3.12).
"""

from __future__ import annotations

import argparse
import csv
import logging
import math
import os
import platform
import re
import sys
import time
from collections import deque
from datetime import datetime

import numpy as np
from scipy import interpolate, signal

__version__ = "5.0.0"

LOG = logging.getLogger("synapse")

# ==============================================================================
# SOGLIE DI QUALITA' (SQI) - VALORI PROVVISORI: DA CONGELARE DOPO IL PILOTA
# ==============================================================================
# Ogni sotto-indice vale 1 nel caso ideale, esattamente 0,5 quando la grandezza
# raggiunge il proprio limite e 0 quando lo supera del doppio. Con SQI = minimo dei
# sotto-indici e SQI_THRESHOLD = 0,50 una finestra e' valida se e solo se TUTTE le
# grandezze sono entro il proprio limite.
# I valori sotto vanno congelati (e dichiarati nella pre-registrazione) dopo il
# pilota su 2 persone e NON vanno piu' modificati durante la raccolta dati.
SQI_THRESHOLD = 0.50        # da congelare dopo il pilota
MAX_MOTION_IOD = 0.03       # da congelare dopo il pilota: spostamento medio per frame / distanza interoculare
MAX_LUMA_STD_RATIO = 0.05   # da congelare dopo il pilota: SD/media della luminanza ROI nella finestra
MIN_SNR_DB = 0.0            # da congelare dopo il pilota: SNR minimo (de Haan e Jeanne 2013), dB
SNR_RAMP_DB = 6.0           # ampiezza della rampa del sotto-indice SNR (dB)
MAX_FRAME_GAP_S = 0.25      # buco massimo tra due frame consecutivi con volto rilevato (s)

# ==============================================================================
# PARAMETRI DI ELABORAZIONE
# ==============================================================================
FS_RESAMPLE = 30.0          # Hz, griglia uniforme dopo il ricampionamento
BANDPASS_LOW_HZ = 0.7       # 42 bpm
BANDPASS_HIGH_HZ = 3.5      # 210 bpm
BUTTER_ORDER = 2            # ordine del prototipo; passa-banda risultante di ordine 4
POS_WINDOW_S = 1.6          # finestra POS (Wang et al. 2017)
WINDOW_HR_S = 15.0          # finestra per HR e SQI
WINDOW_PRV_S = 60.0         # finestra per RMSSD_PRV / SDNN_PRV esplorativi
MIN_WINDOW_FRACTION = 0.90  # una finestra deve coprire almeno il 90% della durata nominale
HR_MIN_BPM = 42.0
HR_MAX_BPM = 210.0
SNR_BAND_HZ = (0.7, 4.0)    # banda in cui si conta la potenza di rumore
SNR_HALF_WIDTH_HZ = 0.1     # semi-ampiezza del template attorno a f0 e 2*f0
PEAK_UPSAMPLE_HZ = 250.0    # spline cubica per localizzare i picchi (risoluzione 4 ms)
MIN_PEAK_DISTANCE_S = 0.33  # 180 bpm
PEAK_DISTANCE_FRACTION = 0.60  # distanza minima = 60% del periodo atteso dalla HR spettrale

# Validazione IBI (solo per la PRV esplorativa)
IBI_MIN_S = 0.30            # 200 bpm
IBI_MAX_S = 1.50            # 40 bpm
IBI_TOLERANCE = 0.20        # +/-20% dalla mediana
MIN_IBI_PAIRS = 20          # coppie adiacenti valide minime per l'RMSSD
MIN_VALID_IBI_FRACTION = 0.80

# ==============================================================================
# PROTOCOLLO DI VALIDAZIONE (pre-registrato)
# ==============================================================================
STABILIZATION_S = 60.0      # riposo iniziale non analizzato come HR (assestamento)
MEASURE_S = 240.0           # misura: letture ogni 30 s, da 60 a 300 s
READING_INTERVAL_S = 30.0   # una lettura del pulsossimetro ogni 30 s
MAX_ENTRY_DELAY_S = 20.0    # tempo massimo per digitare una lettura dopo l'avviso
HR_REF_MIN_BPM = 30.0       # valori digitati fuori da 30-220 bpm vengono rifiutati
HR_REF_MAX_BPM = 220.0
FLASH_S = 3.0               # durata dei messaggi brevi a schermo

# Webcam
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720
CAMERA_FPS = 30.0
DEFAULT_EXPOSURE = -6.0     # DirectShow: 2^-6 s = 15,6 ms (scala logaritmica del driver)
DEFAULT_WB_KELVIN = 4500.0

# Landmark MediaPipe Face Mesh (468 punti)
ROI_INDICES = {
    "fronte": [10, 338, 297, 332, 284, 251, 389, 356, 109, 67, 103, 54, 21, 162],
    "guancia_sx": [205, 50, 123, 147, 213, 192, 214, 187, 117, 118, 119, 120],
    "guancia_dx": [425, 280, 352, 376, 433, 416, 434, 411, 346, 347, 348, 349],
}
EYE_A = (33, 133)    # angoli esterno e interno di un occhio
EYE_B = (362, 263)   # angoli interno ed esterno dell'altro occhio

CSV_COLUMNS = [
    "timestamp_iso", "t_unix_s", "elapsed_s", "sessione", "participant_id", "fase",
    "hr_bpm", "snr_db", "s_motion", "s_luma", "s_snr", "sqi",
    "motion_iod", "luma_std_ratio", "max_gap_s", "fs_eff", "valid_flag", "motivo_scarto",
    "rmssd_prv_ms_esplorativo", "sdnn_prv_ms_esplorativo", "n_coppie_ibi", "frac_ibi_validi",
    "hr_ref_bpm", "marcatore",
]


# ==============================================================================
# 1. ELABORAZIONE DEL SEGNALE (funzioni pure, testabili senza webcam)
# ==============================================================================
def resample_uniform(t, x, fs=FS_RESAMPLE):
    """Ricampiona x (N,) o (N,C) da timestamp irregolari t a una griglia uniforme a fs Hz.

    Restituisce (t_uniforme, x_uniforme). I timestamp devono essere crescenti.
    """
    t = np.asarray(t, dtype=np.float64)
    x = np.asarray(x, dtype=np.float64)
    if t.ndim != 1 or len(t) < 2:
        raise ValueError("servono almeno 2 campioni")
    order = np.argsort(t, kind="stable")
    t, x = t[order], x[order]
    keep = np.concatenate(([True], np.diff(t) > 0))  # elimina timestamp duplicati
    t, x = t[keep], x[keep]
    t_u = np.arange(t[0], t[-1] + 1e-9, 1.0 / fs)
    if x.ndim == 1:
        return t_u, np.interp(t_u, t, x)
    return t_u, np.column_stack([np.interp(t_u, t, x[:, c]) for c in range(x.shape[1])])


def pos_wang2017(rgb, fs=FS_RESAMPLE, win_s=POS_WINDOW_S):
    """Algoritmo POS (Plane-Orthogonal-to-Skin, Wang et al. 2017) con overlap-add.

    rgb: matrice (N, 3) con colonne nell'ordine R, G, B, campionata uniformemente a fs.
    Per ogni finestra di win_s secondi: normalizzazione temporale per la media,
    proiezione S1 = G - B, S2 = G + B - 2R, h = S1 + (std S1 / std S2) * S2,
    sottrazione della media e somma sovrapposta nel segnale di uscita.
    """
    rgb = np.asarray(rgb, dtype=np.float64)
    n = rgb.shape[0]
    win = int(math.ceil(win_s * fs))
    out = np.zeros(n)
    if n < win:
        return out
    for start in range(0, n - win + 1):
        block = rgb[start:start + win]
        mean = block.mean(axis=0)
        if np.any(mean <= 1e-9):
            continue
        cn = block / mean
        s1 = cn[:, 1] - cn[:, 2]
        s2 = cn[:, 1] + cn[:, 2] - 2.0 * cn[:, 0]
        sd2 = s2.std()
        alpha = s1.std() / sd2 if sd2 > 1e-12 else 0.0
        h = s1 + alpha * s2
        out[start:start + win] += h - h.mean()
    return out


def design_bandpass(fs, low=BANDPASS_LOW_HZ, high=BANDPASS_HIGH_HZ, order=BUTTER_ORDER):
    """Butterworth passa-banda in forma di sezioni del secondo ordine (SOS)."""
    high = min(high, 0.45 * fs)
    return signal.butter(order, [low, high], btype="bandpass", fs=fs, output="sos")


def bandpass_sos(x, fs, low=BANDPASS_LOW_HZ, high=BANDPASS_HIGH_HZ, order=BUTTER_ORDER):
    """Filtro passa-banda a fase zero (sosfiltfilt). Restituisce None se x e' troppo corto."""
    x = np.asarray(x, dtype=np.float64)
    sos = design_bandpass(fs, low, high, order)
    padlen = 3 * (2 * len(sos) + 1)
    if len(x) <= padlen:
        return None
    return signal.sosfiltfilt(sos, x)


def estimate_hr_welch(x, fs):
    """HR (bpm) dal picco della densita' spettrale di Welch nella banda 0,7-3,5 Hz.

    Restituisce (hr_bpm, f0_hz). Il picco e' raffinato con interpolazione parabolica.
    """
    x = np.asarray(x, dtype=np.float64)
    nperseg = min(len(x), int(round(12.0 * fs)))
    if nperseg < int(4 * fs):
        return float("nan"), float("nan")
    nfft = max(4096, int(2 ** math.ceil(math.log2(nperseg))))
    freqs, psd = signal.welch(x, fs=fs, window="hann", nperseg=nperseg,
                              noverlap=nperseg // 2, nfft=nfft, detrend="constant")
    band = (freqs >= BANDPASS_LOW_HZ) & (freqs <= BANDPASS_HIGH_HZ)
    if not np.any(band) or not np.any(psd[band] > 0):
        return float("nan"), float("nan")
    idx_band = np.flatnonzero(band)
    k = idx_band[np.argmax(psd[band])]
    f0 = freqs[k]
    if 0 < k < len(psd) - 1:
        a, b, c = psd[k - 1], psd[k], psd[k + 1]
        den = a - 2 * b + c
        if abs(den) > 1e-30:
            delta = 0.5 * (a - c) / den
            if abs(delta) <= 1.0:
                f0 = f0 + delta * (freqs[1] - freqs[0])
    return float(f0 * 60.0), float(f0)


def snr_de_haan(x, fs, f0_hz, half_width=SNR_HALF_WIDTH_HZ, band=SNR_BAND_HZ):
    """SNR spettrale secondo de Haan e Jeanne (2013), in dB.

    SNR = 10 log10( sum_f (U(f) S(f))^2 / sum_f ((1 - U(f)) S(f))^2 )
    dove S e' lo spettro di ampiezza e U un template binario che vale 1 entro
    +/-half_width Hz attorno alla fondamentale f0 e alla seconda armonica 2*f0,
    0 altrove. Le somme sono limitate alla banda `band`.
    Qui f0 e' stimata dal segnale stesso (SNR "cieco", senza sensore di riferimento).
    """
    x = np.asarray(x, dtype=np.float64)
    if not np.isfinite(f0_hz) or len(x) < 8:
        return float("nan")
    x = x - x.mean()
    nfft = max(8192, int(2 ** math.ceil(math.log2(len(x)))))
    win = np.hanning(len(x))
    spec = np.abs(np.fft.rfft(x * win, n=nfft)) ** 2
    freqs = np.fft.rfftfreq(nfft, d=1.0 / fs)
    in_band = (freqs >= band[0]) & (freqs <= band[1])
    template = (np.abs(freqs - f0_hz) <= half_width) | (np.abs(freqs - 2.0 * f0_hz) <= half_width)
    p_signal = spec[in_band & template].sum()
    p_noise = spec[in_band & ~template].sum()
    if p_signal <= 0 or p_noise <= 0:
        return float("nan")
    return float(10.0 * np.log10(p_signal / p_noise))


def luma_std_ratio(rgb):
    """Instabilita' relativa della luminanza della ROI (SD / media) nella finestra."""
    rgb = np.asarray(rgb, dtype=np.float64)
    luma = 0.299 * rgb[:, 0] + 0.587 * rgb[:, 1] + 0.114 * rgb[:, 2]
    m = luma.mean()
    return float(luma.std() / m) if m > 1e-9 else float("inf")


def _ramp_down(value, limit):
    """1 a valore 0, 0,5 al limite, 0 al doppio del limite."""
    if not np.isfinite(value):
        return 0.0
    return float(np.clip(1.0 - 0.5 * value / limit, 0.0, 1.0))


def compute_sqi(motion_iod, luma_ratio, snr_db):
    """SQI = minimo dei sotto-indici di movimento, luminanza e SNR (ciascuno in [0, 1])."""
    s_motion = _ramp_down(motion_iod, MAX_MOTION_IOD)
    s_luma = _ramp_down(luma_ratio, MAX_LUMA_STD_RATIO)
    if np.isfinite(snr_db):
        s_snr = float(np.clip(0.5 + (snr_db - MIN_SNR_DB) / (2.0 * SNR_RAMP_DB), 0.0, 1.0))
    else:
        s_snr = 0.0
    return {"s_motion": s_motion, "s_luma": s_luma, "s_snr": s_snr,
            "sqi": min(s_motion, s_luma, s_snr)}


def detect_peak_times(x, fs, hr_bpm=None, upsample_hz=PEAK_UPSAMPLE_HZ,
                      min_distance_s=MIN_PEAK_DISTANCE_S):
    """Tempi (s, relativi all'inizio di x) dei picchi sistolici, affinati con spline cubica.

    Se e' nota la HR spettrale della finestra, la distanza minima tra picchi diventa il
    60% del periodo atteso: evita di spezzare un battito in due picchi spuri.
    """
    x = np.asarray(x, dtype=np.float64)
    if len(x) < int(3 * fs):
        return np.array([])
    if hr_bpm is not None and np.isfinite(hr_bpm) and hr_bpm > 0:
        min_distance_s = max(min_distance_s, PEAK_DISTANCE_FRACTION * 60.0 / hr_bpm)
    t = np.arange(len(x)) / fs
    t_up = np.arange(0.0, t[-1], 1.0 / upsample_hz)
    y = interpolate.CubicSpline(t, x)(t_up)
    prominence = max(0.3 * float(np.std(y)), 1e-12)
    peaks, _ = signal.find_peaks(y, distance=int(min_distance_s * upsample_hz),
                                 prominence=prominence)
    return t_up[peaks]


def ibi_metrics_safe(beat_times_s, tolerance=IBI_TOLERANCE, min_pairs=MIN_IBI_PAIRS,
                     min_valid_fraction=MIN_VALID_IBI_FRACTION):
    """RMSSD e SDNN (ms) dai tempi dei battiti, senza intervalli fittizi.

    Gli IBI si calcolano con np.diff su TUTTI i battiti (nessun battito rimosso prima);
    il resto della regola e' in ibi_metrics_from_intervals.
    """
    bt = np.asarray(beat_times_s, dtype=np.float64)
    if len(bt) < 3:
        return ibi_metrics_from_intervals([], tolerance, min_pairs, min_valid_fraction)
    return ibi_metrics_from_intervals(np.diff(bt), tolerance, min_pairs, min_valid_fraction)


def ibi_metrics_from_intervals(ibi_s, tolerance=IBI_TOLERANCE, min_pairs=MIN_IBI_PAIRS,
                               min_valid_fraction=MIN_VALID_IBI_FRACTION):
    """RMSSD e SDNN (ms) da una sequenza ORDINATA di intervalli consecutivi (s).

    1. Nessun intervallo viene rimosso: quelli anomali vengono solo marcati. Un NaN nella
       sequenza indica una discontinuita' e interrompe l'adiacenza.
    2. Un IBI e' valido se e' fisiologico (0,30-1,50 s) ed entro +/-20% dalla mediana.
    3. Le differenze successive usano solo coppie di IBI ADIACENTI entrambi validi.
    4. Se le coppie sono meno di min_pairs, o gli IBI validi meno di min_valid_fraction,
       RMSSD e SDNN valgono NaN (finestra non attendibile).
    """
    out = {"rmssd_ms": float("nan"), "sdnn_ms": float("nan"), "n_ibi": 0,
           "n_ibi_validi": 0, "n_coppie": 0, "frac_validi": float("nan")}
    ibi = np.asarray(ibi_s, dtype=np.float64)
    if len(ibi) < 2:
        return out
    out["n_ibi"] = int(len(ibi))
    phys = (ibi >= IBI_MIN_S) & (ibi <= IBI_MAX_S)
    if phys.sum() < 3:
        out["frac_validi"] = 0.0
        return out
    med = np.median(ibi[phys])
    valid = phys & (np.abs(ibi - med) <= tolerance * med)
    pairs = valid[:-1] & valid[1:]
    succ = np.diff(ibi)[pairs]
    out["n_ibi_validi"] = int(valid.sum())
    out["n_coppie"] = int(pairs.sum())
    n_finite = int(np.isfinite(ibi).sum())  # i NaN di discontinuita' non sono IBI
    out["frac_validi"] = float(valid.sum() / n_finite) if n_finite else 0.0
    if out["frac_validi"] < min_valid_fraction:
        return out
    if len(succ) >= min_pairs:
        out["rmssd_ms"] = float(np.sqrt(np.mean(succ ** 2)) * 1000.0)
    if valid.sum() >= max(3, min_pairs // 2):
        out["sdnn_ms"] = float(np.std(ibi[valid], ddof=1) * 1000.0)
    return out


def analyze_hr_window(t, rgb, motion_values, nominal_s=WINDOW_HR_S, fs=FS_RESAMPLE):
    """Analizza una finestra HR: restituisce HR, SNR, sotto-indici, SQI e validita'.

    t: timestamp monotoni (s) dei frame con volto; rgb: (N, 3) in ordine R, G, B;
    motion_values: spostamenti per frame normalizzati sull'IOD dentro la finestra.
    """
    res = {"hr_bpm": float("nan"), "snr_db": float("nan"), "s_motion": 0.0, "s_luma": 0.0,
           "s_snr": 0.0, "sqi": 0.0, "motion_iod": float("nan"), "luma_std_ratio": float("nan"),
           "max_gap_s": float("nan"), "fs_eff": float("nan"), "valid": False, "motivo": ""}
    t = np.asarray(t, dtype=np.float64)
    if len(t) < 10:
        res["motivo"] = "pochi frame"
        return res
    duration = t[-1] - t[0]
    res["max_gap_s"] = float(np.max(np.diff(t)))
    res["fs_eff"] = float((len(t) - 1) / duration) if duration > 0 else float("nan")
    if duration < MIN_WINDOW_FRACTION * nominal_s:
        res["motivo"] = "finestra incompleta"
        return res
    _, rgb_u = resample_uniform(t, rgb, fs)
    pulse = pos_wang2017(rgb_u, fs)
    filt = bandpass_sos(pulse, fs)
    if filt is None:
        res["motivo"] = "finestra troppo corta per il filtro"
        return res
    hr, f0 = estimate_hr_welch(filt, fs)
    snr = snr_de_haan(pulse, fs, f0)
    mot = float(np.mean(motion_values)) if len(motion_values) else float("nan")
    lum = luma_std_ratio(rgb)
    sq = compute_sqi(mot, lum, snr)
    res.update(sq)
    res.update({"hr_bpm": hr, "snr_db": snr, "motion_iod": mot, "luma_std_ratio": lum})
    reasons = []
    if sq["s_motion"] < SQI_THRESHOLD:
        reasons.append("movimento")
    if sq["s_luma"] < SQI_THRESHOLD:
        reasons.append("luce")
    if sq["s_snr"] < SQI_THRESHOLD:
        reasons.append("SNR")
    if not (HR_MIN_BPM <= hr <= HR_MAX_BPM):
        reasons.append("HR fuori range")
    if res["max_gap_s"] > MAX_FRAME_GAP_S:
        reasons.append("buco tra frame")
    res["valid"] = (sq["sqi"] >= SQI_THRESHOLD) and not reasons
    res["motivo"] = "+".join(reasons)
    return res


def analyze_prv_window(t, rgb, nominal_s=WINDOW_PRV_S, fs=FS_RESAMPLE):
    """ESPLORATIVO, NON VALIDATO: RMSSD_PRV e SDNN_PRV su una finestra di 60 s."""
    t = np.asarray(t, dtype=np.float64)
    empty = ibi_metrics_safe([])
    if len(t) < 10 or (t[-1] - t[0]) < MIN_WINDOW_FRACTION * nominal_s:
        return empty
    if np.max(np.diff(t)) > MAX_FRAME_GAP_S:
        return empty
    t_u, rgb_u = resample_uniform(t, rgb, fs)
    filt = bandpass_sos(pos_wang2017(rgb_u, fs), fs)
    if filt is None:
        return empty
    hr_spec, _ = estimate_hr_welch(filt, fs)
    beats = detect_peak_times(filt, fs, hr_bpm=hr_spec) + t_u[0]
    return ibi_metrics_safe(beats)


# ==============================================================================
# 2. GEOMETRIA DEL VOLTO: ROI, CENTROIDE E MOVIMENTO NORMALIZZATO (IOD)
# ==============================================================================
def landmarks_to_xy(landmarks, img_w, img_h):
    """Converte i landmark normalizzati di MediaPipe in pixel, matrice (468, 2)."""
    return np.array([(lm.x * img_w, lm.y * img_h) for lm in landmarks], dtype=np.float64)


def interocular_distance(xy):
    """Distanza tra i centri dei due occhi (pixel), da landmark 33/133 e 362/263."""
    c_a = 0.5 * (xy[EYE_A[0]] + xy[EYE_A[1]])
    c_b = 0.5 * (xy[EYE_B[0]] + xy[EYE_B[1]])
    return float(np.linalg.norm(c_a - c_b))


def roi_centroid(xy):
    """Centroide dei landmark delle ROI (pixel)."""
    idx = [i for v in ROI_INDICES.values() for i in v]
    return xy[idx].mean(axis=0)


def normalized_motion(prev_centroid, centroid, iod):
    """Spostamento del volto tra due frame diviso la distanza interoculare (adimensionale)."""
    if prev_centroid is None or not np.isfinite(iod) or iod <= 1e-6:
        return float("nan")
    return float(np.linalg.norm(np.asarray(centroid) - np.asarray(prev_centroid)) / iod)


def extract_roi_rgb(frame_bgr, xy):
    """Media R, G, B (in quest'ordine) dentro la ROI fronte + guance; restituisce (rgb, mask)."""
    import cv2
    h, w = frame_bgr.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    for indices in ROI_INDICES.values():
        pts = np.round(xy[indices]).astype(np.int32)
        cv2.fillConvexPoly(mask, cv2.convexHull(pts), 255)
    if cv2.countNonZero(mask) < 200:
        return None, mask
    b, g, r, _ = cv2.mean(frame_bgr, mask=mask)  # OpenCV restituisce B, G, R
    return np.array([r, g, b], dtype=np.float64), mask


# ==============================================================================
# 3. PROTOCOLLO A TEMPO E LETTURE DEL PULSOSSIMETRO
# ==============================================================================
def reading_marks(stab_s=STABILIZATION_S, measure_s=MEASURE_S, interval_s=READING_INTERVAL_S):
    """Istanti (s dal tasto 's') in cui leggere il pulsossimetro: ogni 30 s, da 60 a 300 s."""
    return np.arange(stab_s, stab_s + measure_s + 1e-9, interval_s)


def protocol_phase(elapsed_s, stab_s=STABILIZATION_S, measure_s=MEASURE_S):
    """Fase del protocollo dal tempo trascorso (None = protocollo non ancora avviato)."""
    if elapsed_s is None:
        return "PREPARAZIONE"
    if elapsed_s < stab_s:
        return "STABILIZZAZIONE"
    if elapsed_s <= stab_s + measure_s + 0.5:
        return "MISURA"
    return "FINE"


class ManualEntry:
    """Raccoglie le cifre digitate nella finestra OpenCV e restituisce un valore in bpm.

    feed(key) riceve il codice di cv2.waitKey(1) & 0xFF e restituisce:
      None                -> nessun valore completo (cifra aggiunta o tasto ignorato)
      ("valore", bpm)     -> Invio premuto con un numero valido (30-220 bpm)
      ("errore", testo)   -> Invio premuto senza numero o con un valore fuori intervallo
    """

    KEY_BACKSPACE = 8
    KEY_ESC = 27
    KEYS_ENTER = (10, 13)

    def __init__(self, max_digits=3):
        self.max_digits = max_digits
        self.buffer = ""

    def feed(self, key):
        if 48 <= key <= 57:
            if len(self.buffer) < self.max_digits:
                self.buffer += chr(key)
            return None
        if key == self.KEY_BACKSPACE:
            self.buffer = self.buffer[:-1]
            return None
        if key == self.KEY_ESC:
            self.buffer = ""
            return None
        if key in self.KEYS_ENTER:
            if not self.buffer:
                return ("errore", "nessun numero digitato")
            value = float(self.buffer)
            self.buffer = ""
            if not (HR_REF_MIN_BPM <= value <= HR_REF_MAX_BPM):
                return ("errore", f"valore {value:.0f} fuori dall'intervallo "
                                  f"{HR_REF_MIN_BPM:.0f}-{HR_REF_MAX_BPM:.0f} bpm")
            return ("valore", value)
        return None


class ReadingLog:
    """Letture del pulsossimetro previste dal protocollo e loro scrittura su CSV.

    Un valore digitato viene assegnato alla lettura piu' recente il cui avviso e'
    comparso da non piu' di max_delay_s secondi. Un secondo valore per la stessa lettura
    (entro lo stesso intervallo) e' una correzione: viene scritto come nuova riga con
    nota "correzione" e l'analisi tiene l'ultima. Alla chiusura, le letture mancanti
    vengono scritte con hr_ref_bpm vuoto, cosi' restano contate.
    """

    COLUMNS = ["participant_id", "sessione", "lettura_n", "elapsed_s", "hr_ref_bpm",
               "elapsed_inserimento_s", "ritardo_s", "nota"]

    def __init__(self, writer, participant_id, sessione, marks=None, max_delay_s=MAX_ENTRY_DELAY_S):
        self.writer = writer
        self.pid = participant_id
        self.sessione = sessione
        self.marks = np.asarray(reading_marks() if marks is None else marks, dtype=np.float64)
        self.max_delay_s = max_delay_s
        self.values = {}

    def target(self, elapsed_s):
        """Indice della lettura a cui va assegnato un valore digitato ora (o None)."""
        if elapsed_s is None:
            return None
        idx = None
        for i, m in enumerate(self.marks):
            if m <= elapsed_s + 1e-9 and elapsed_s - m <= self.max_delay_s:
                idx = i
        return idx

    def awaiting(self, elapsed_s):
        """Indice della lettura richiesta a schermo e non ancora inserita (o None)."""
        i = self.target(elapsed_s)
        return i if i is not None and i not in self.values else None

    def seconds_to_next(self, elapsed_s):
        if elapsed_s is None:
            return None
        future = self.marks[self.marks > elapsed_s + 1e-9]
        return float(future[0] - elapsed_s) if len(future) else None

    def commit(self, value, elapsed_s):
        """Registra un valore; restituisce l'indice della lettura o None se nessuna e' attesa."""
        i = self.target(elapsed_s)
        if i is None:
            return None
        nota = "correzione" if i in self.values else ""
        self.values[i] = float(value)
        self._write(i, f"{value:.0f}", f"{elapsed_s:.3f}", f"{elapsed_s - self.marks[i]:.1f}", nota)
        return i

    def _write(self, i, hr_txt, t_ins_txt, delay_txt, nota):
        if self.writer is None:
            return
        self.writer.writerow({
            "participant_id": self.pid, "sessione": self.sessione, "lettura_n": i + 1,
            "elapsed_s": f"{self.marks[i]:.1f}", "hr_ref_bpm": hr_txt,
            "elapsed_inserimento_s": t_ins_txt, "ritardo_s": delay_txt, "nota": nota,
        })

    def close(self, elapsed_end_s):
        """Scrive le letture mancanti; restituisce il numero di letture mancanti."""
        missing = 0
        for i, m in enumerate(self.marks):
            if i in self.values:
                continue
            missing += 1
            if elapsed_end_s is not None and m <= elapsed_end_s:
                nota = "non inserita"
            else:
                nota = "non raggiunta (sessione chiusa prima)"
            self._write(i, "", "", "", nota)
        return missing

    @property
    def n_done(self):
        return len(self.values)


def _beep():
    """Avviso sonoro breve e NON bloccante (solo Windows); altrove nessun suono."""
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK)
    except Exception:
        pass


# ==============================================================================
# 4. WEBCAM: ESPOSIZIONE E BILANCIAMENTO DEL BIANCO MANUALI
# ==============================================================================
def configure_camera(cap, manual=True, exposure=DEFAULT_EXPOSURE, wb_kelvin=DEFAULT_WB_KELVIN):
    """Prova a disattivare auto-esposizione e auto-bilanciamento del bianco.

    Ogni impostazione e' tentata in try/except; il driver puo' rifiutarla (set -> False)
    o ignorarla in silenzio. Il rapporto (valore richiesto, accettato, riletto) finisce nel
    log della sessione. Se il driver non collabora, il fallback e' la finestra del driver
    (--impostazioni-driver) e, in ogni caso, il sotto-indice di luminanza dell'SQI.
    """
    import cv2
    report = {}

    def _try(name, prop_id, value):
        if prop_id is None:
            report[name] = {"richiesto": value, "accettato": False, "riletto": None,
                            "nota": "proprieta' assente in questa build di OpenCV"}
            LOG.warning("Webcam: %s non disponibile in questa build di OpenCV.", name)
            return False
        try:
            accepted = bool(cap.set(prop_id, value))
            readback = cap.get(prop_id)
        except Exception as exc:  # driver o backend che sollevano eccezioni
            report[name] = {"richiesto": value, "accettato": False, "riletto": None,
                            "nota": f"eccezione: {exc!r}"}
            LOG.warning("Webcam: impostazione %s=%s fallita con eccezione %r. Fallback: "
                        "automatico del driver.", name, value, exc)
            return False
        report[name] = {"richiesto": value, "accettato": accepted, "riletto": readback}
        if accepted:
            LOG.info("Webcam: %s richiesto %s, riletto %s.", name, value, readback)
        else:
            LOG.warning("Webcam: il driver NON accetta %s=%s (riletto %s). Fallback: "
                        "usare --impostazioni-driver o affidarsi al controllo SQI della luce.",
                        name, value, readback)
        return accepted

    if not manual:
        LOG.info("Webcam: auto-esposizione e auto-WB lasciati attivi (--camera-auto).")
        return report
    # Convenzione DirectShow/V4L2 in OpenCV: 0.25 = esposizione manuale, 0.75 = automatica.
    _try("CAP_PROP_AUTO_EXPOSURE", getattr(cv2, "CAP_PROP_AUTO_EXPOSURE", None), 0.25)
    _try("CAP_PROP_EXPOSURE", getattr(cv2, "CAP_PROP_EXPOSURE", None), exposure)
    _try("CAP_PROP_AUTO_WB", getattr(cv2, "CAP_PROP_AUTO_WB", None), 0)
    _try("CAP_PROP_WB_TEMPERATURE", getattr(cv2, "CAP_PROP_WB_TEMPERATURE", None), wb_kelvin)
    return report


# ==============================================================================
# 5. GROUND TRUTH UBFC-rPPG (PIANO B)
# ==============================================================================
def load_ubfc_ground_truth(path):
    """Legge la HR di riferimento di UBFC-rPPG. Restituisce (t_s, hr_bpm).

    - DATASET_2 ('ground_truth.txt'): 3 righe = segnale PPG, HR (bpm), tempo (s).
    - DATASET_1 ('gtdump.xmp'): CSV con colonne tempo (ms), HR, SpO2, PPG.
    Il formato e' quello descritto dagli autori del dataset: verificarlo sui file scaricati.
    """
    name = os.path.basename(path).lower()
    if name.endswith(".xmp"):
        data = np.loadtxt(path, delimiter=",")
        return data[:, 0] / 1000.0, data[:, 1]
    data = np.loadtxt(path)
    if data.ndim != 2 or data.shape[0] < 3:
        raise ValueError(f"formato ground truth inatteso in {path}: forma {data.shape}")
    return data[2], data[1]


def reference_hr_in_window(t_gt, hr_gt, t_start, t_end):
    """Media della HR di riferimento nell'intervallo [t_start, t_end]."""
    sel = (t_gt >= t_start) & (t_gt <= t_end) & np.isfinite(hr_gt) & (hr_gt > 0)
    return float(np.mean(hr_gt[sel])) if np.any(sel) else float("nan")


# ==============================================================================
# 6. SESSIONE (webcam o video): BUFFER, ANALISI E CSV
# ==============================================================================
def _fmt(v, nd=2):
    if v is None:
        return ""
    if isinstance(v, (float, np.floating)):
        return f"{v:.{nd}f}" if np.isfinite(v) else ""
    return str(v)


class Session:
    """Buffer dei frame, analisi a finestra ogni secondo e scrittura del CSV."""

    def __init__(self, writer, participant_id, sessione):
        self.writer = writer
        self.pid = participant_id
        self.sessione = sessione
        maxlen = int(WINDOW_PRV_S * CAMERA_FPS * 2)
        self.t = deque(maxlen=maxlen)
        self.rgb = deque(maxlen=maxlen)
        self.motion = deque(maxlen=maxlen)   # (t, motion_iod)
        self.prev_centroid = None
        self.fase = "PREPARAZIONE"
        self.marker = ""
        self.last_row_t = None
        self.last = None

    def add_frame(self, t_mono, rgb, centroid, iod):
        m = normalized_motion(self.prev_centroid, centroid, iod)
        self.prev_centroid = centroid
        self.t.append(t_mono)
        self.rgb.append(rgb)
        if np.isfinite(m):
            self.motion.append((t_mono, m))

    def face_lost(self):
        self.prev_centroid = None

    def maybe_write_row(self, t_mono, t_unix, elapsed, hr_ref=float("nan"), write=True):
        """Ogni secondo analizza le finestre; se write=True scrive una riga di CSV.

        Restituisce (risultato_HR, risultato_PRV) oppure None se non e' ancora il momento.
        """
        if self.last_row_t is not None and t_mono - self.last_row_t < 1.0:
            return None
        if len(self.t) < 10:
            return None
        self.last_row_t = t_mono
        t_all = np.fromiter(self.t, dtype=np.float64)
        rgb_all = np.array(self.rgb, dtype=np.float64)
        sel_hr = t_all >= t_mono - WINDOW_HR_S
        mot = [m for (tm, m) in self.motion if tm >= t_mono - WINDOW_HR_S]
        res = analyze_hr_window(t_all[sel_hr], rgb_all[sel_hr], mot)
        prv = ibi_metrics_safe([])
        if res["valid"]:
            sel_prv = t_all >= t_mono - WINDOW_PRV_S
            prv = analyze_prv_window(t_all[sel_prv], rgb_all[sel_prv])
        if write and self.writer is not None:
            self.writer.writerow({
                "timestamp_iso": datetime.fromtimestamp(t_unix).isoformat(timespec="milliseconds"),
                "t_unix_s": f"{t_unix:.3f}", "elapsed_s": f"{elapsed:.3f}",
                "sessione": self.sessione, "participant_id": self.pid, "fase": self.fase,
                "hr_bpm": _fmt(res["hr_bpm"]), "snr_db": _fmt(res["snr_db"]),
                "s_motion": _fmt(res["s_motion"], 3), "s_luma": _fmt(res["s_luma"], 3),
                "s_snr": _fmt(res["s_snr"], 3), "sqi": _fmt(res["sqi"], 3),
                "motion_iod": _fmt(res["motion_iod"], 4),
                "luma_std_ratio": _fmt(res["luma_std_ratio"], 4),
                "max_gap_s": _fmt(res["max_gap_s"], 3), "fs_eff": _fmt(res["fs_eff"]),
                "valid_flag": int(res["valid"]), "motivo_scarto": res["motivo"],
                "rmssd_prv_ms_esplorativo": _fmt(prv["rmssd_ms"]),
                "sdnn_prv_ms_esplorativo": _fmt(prv["sdnn_ms"]),
                "n_coppie_ibi": prv["n_coppie"], "frac_ibi_validi": _fmt(prv["frac_validi"], 3),
                "hr_ref_bpm": _fmt(hr_ref), "marcatore": self.marker,
            })
            self.marker = ""
        self.last = (res, prv)
        return res, prv


def _validate_id(pid):
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,20}", pid or ""):
        raise SystemExit("ID partecipante non valido: usare solo codici pseudonimi come S01 "
                         "(lettere, cifre, _ e -; nessun nome o cognome).")
    return pid


def _setup_logging(log_path=None):
    LOG.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    if not LOG.handlers:
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        LOG.addHandler(sh)
    if log_path:
        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setFormatter(fmt)
        LOG.addHandler(fh)


def _log_environment():
    import cv2
    import mediapipe as mp
    import scipy
    LOG.info("SYNAPSE MVP %s | Python %s | %s", __version__, platform.python_version(),
             platform.platform())
    LOG.info("numpy %s | scipy %s | opencv %s | mediapipe %s", np.__version__,
             scipy.__version__, cv2.__version__, mp.__version__)
    LOG.info("Soglie (da congelare dopo il pilota): SQI>=%.2f, motion<=%.3f IOD/frame, "
             "luma<=%.3f, SNR>=%.1f dB", SQI_THRESHOLD, MAX_MOTION_IOD, MAX_LUMA_STD_RATIO, MIN_SNR_DB)
    LOG.info("Protocollo: stabilizzazione %.0f s, misura %.0f s, letture ogni %.0f s",
             STABILIZATION_S, MEASURE_S, READING_INTERVAL_S)


def _open_face_mesh():
    import mediapipe as mp
    return mp.solutions.face_mesh.FaceMesh(
        max_num_faces=1, refine_landmarks=False,
        min_detection_confidence=0.6, min_tracking_confidence=0.6,
    )


def status_text(phase, res, show_hr):
    """Testo e colore (BGR) della riga di stato.

    La HR della webcam NON viene mai mostrata (salvo show_hr): chi legge il pulsossimetro
    non deve essere condizionato dal numero della webcam (operatore in cieco).
    """
    if res is None:
        return "IN ATTESA DEL VOLTO", (0, 200, 255)
    if not res["valid"]:
        return f"MISURA NON ATTENDIBILE ({res['motivo'] or 'SQI'})", (0, 0, 255)
    if not show_hr:
        return "SEGNALE OK", (0, 255, 0)
    return f"SEGNALE OK - HR {res['hr_bpm']:.1f} bpm ({phase})", (0, 255, 0)


def _draw_hud(frame, session, readings, entry, status, color, elapsed, flash):
    import cv2
    h, w = frame.shape[:2]
    cv2.rectangle(frame, (15, 15), (min(w - 15, 760), 175), (0, 0, 0), -1)
    cv2.putText(frame, status, (25, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2)
    sqi_txt = f"{session.last[0]['sqi']:.2f}" if session.last is not None else "--"
    if elapsed is None:
        line2 = f"PREPARAZIONE | SQI {sqi_txt} | posiziona il volto e premi s per iniziare"
    else:
        nxt = readings.seconds_to_next(elapsed)
        nxt_txt = f"prossima lettura tra {nxt:.0f} s" if nxt is not None else "letture terminate"
        line2 = (f"t = {elapsed:5.0f} s | {session.fase} | SQI {sqi_txt} | {nxt_txt} | "
                 f"letture {readings.n_done}/{len(readings.marks)}")
    cv2.putText(frame, line2, (25, 82), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    cv2.putText(frame, f"Numero digitato: {entry.buffer or '-'}", (25, 110),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 0), 1)
    if flash:
        cv2.putText(frame, flash, (25, 136), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1)
    cv2.putText(frame, "s=inizio  cifre+Invio=lettura  Esc=cancella  m=marcatore  q=esci",
                (25, 162), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1)
    i = readings.awaiting(elapsed)
    if i is not None:
        cv2.rectangle(frame, (15, h - 80), (w - 15, h - 20), (0, 180, 255), -1)
        cv2.putText(frame, f"LETTURA {i + 1}: leggi ORA il pulsossimetro, digita il valore e premi Invio",
                    (30, h - 42), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    elif session.fase == "FINE":
        cv2.rectangle(frame, (15, h - 80), (w - 15, h - 20), (0, 160, 0), -1)
        cv2.putText(frame, "MISURA COMPLETATA: premi q per chiudere e salvare",
                    (30, h - 42), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)


def run_webcam(args, session, readings):
    """Sessione di validazione con la webcam. Restituisce il tempo trascorso alla chiusura."""
    import cv2
    if args.no_gui:
        raise SystemExit("La modalita' webcam richiede la finestra (servono i tasti): togliere --no-gui.")
    backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
    cap = cv2.VideoCapture(args.camera, backend)
    if not cap.isOpened():
        raise SystemExit("Impossibile aprire la webcam (indice %d)." % args.camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
    cap.set(cv2.CAP_PROP_FPS, CAMERA_FPS)
    if args.impostazioni_driver:
        try:
            cap.set(cv2.CAP_PROP_SETTINGS, 1)
            LOG.info("Aperta la finestra delle impostazioni del driver: bloccare esposizione "
                     "e bilanciamento del bianco, poi chiuderla.")
        except Exception as exc:
            LOG.warning("Finestra del driver non disponibile: %r", exc)
    LOG.info("Attendo 3 s per la stabilizzazione automatica prima del blocco manuale.")
    t_wait = time.monotonic()
    while time.monotonic() - t_wait < 3.0:
        cap.read()
    report = configure_camera(cap, manual=not args.camera_auto, exposure=args.esposizione,
                              wb_kelvin=args.wb)
    LOG.info("Rapporto webcam: %s", report)
    face_mesh = _open_face_mesh()
    entry = ManualEntry()
    t_start = None
    elapsed = None
    last_cued = None
    flash, flash_until = "", 0.0
    status, color = "IN ATTESA DEL VOLTO", (0, 200, 255)
    try:
        while True:
            ok, frame = cap.read()
            t_mono, t_unix = time.monotonic(), time.time()
            if not ok:
                continue
            elapsed = (t_mono - t_start) if t_start is not None else None
            session.fase = protocol_phase(elapsed)
            h, w = frame.shape[:2]
            results = face_mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            mask = None
            if results.multi_face_landmarks:
                xy = landmarks_to_xy(results.multi_face_landmarks[0].landmark, w, h)
                rgb, mask = extract_roi_rgb(frame, xy)
                if rgb is not None:
                    session.add_frame(t_mono, rgb, roi_centroid(xy), interocular_distance(xy))
            else:
                session.face_lost()
            out = session.maybe_write_row(t_mono, t_unix, elapsed if elapsed is not None else 0.0,
                                          write=t_start is not None)
            if out is not None:
                status, color = status_text(session.fase, out[0], args.mostra_hr)
            if not results.multi_face_landmarks:
                status, color = "VOLTO NON RILEVATO", (0, 140, 255)
            awaiting = readings.awaiting(elapsed)
            if awaiting is not None and awaiting != last_cued:
                last_cued = awaiting
                LOG.info("Richiesta lettura %d (t = %.1f s).", awaiting + 1, elapsed)
                if not args.senza_suono:
                    _beep()
            view = frame.copy()
            if mask is not None:
                overlay = view.copy()
                overlay[mask > 0] = (0, 255, 0)
                view = cv2.addWeighted(overlay, 0.2, view, 0.8, 0)
            view = cv2.flip(view, 1)  # specchio solo per la visualizzazione
            _draw_hud(view, session, readings, entry, status, color, elapsed,
                      flash if t_mono < flash_until else "")
            cv2.imshow("SYNAPSE MVP v5 (FAST 2027) - validazione HR", view)
            key = cv2.waitKey(1) & 0xFF
            if key == 255:
                continue
            if key == ord("q"):
                break
            if key == ord("s"):
                if t_start is None:
                    t_start = time.monotonic()
                    LOG.info("Protocollo avviato: stabilizzazione %.0f s, poi misura %.0f s.",
                             STABILIZATION_S, MEASURE_S)
                continue
            if key == ord("m"):
                session.marker = f"M@{elapsed:.1f}s" if elapsed is not None else "M@prep"
                LOG.info("Marcatore inserito: %s", session.marker)
                continue
            outcome = entry.feed(key)
            if outcome is None:
                continue
            kind, val = outcome
            if kind == "errore":
                flash, flash_until = f"Valore non accettato: {val}", t_mono + FLASH_S
                LOG.warning("Inserimento rifiutato: %s", val)
                continue
            i = readings.commit(val, elapsed)
            if i is None:
                flash = "Nessuna lettura richiesta ora: valore ignorato (annotarlo sul foglio)"
                LOG.warning("Valore %.0f digitato fuori dalla finestra di lettura (t = %s).", val,
                            f"{elapsed:.1f} s" if elapsed is not None else "prima dell'avvio")
            else:
                flash = f"Lettura {i + 1} registrata: {val:.0f} bpm"
                LOG.info("Lettura %d registrata: %.0f bpm (t = %.1f s).", i + 1, val, elapsed)
            flash_until = t_mono + FLASH_S
    finally:
        cap.release()
        face_mesh.close()
        cv2.destroyAllWindows()
    return elapsed


def run_video(args, session):
    """Piano B: elabora un file video (es. UBFC-rPPG) invece della webcam."""
    import cv2
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"Impossibile aprire il video {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or CAMERA_FPS
    t_gt = hr_gt = None
    if args.gt:
        t_gt, hr_gt = load_ubfc_ground_truth(args.gt)
        LOG.info("Ground truth: %d campioni, %.1f s", len(t_gt), t_gt[-1] - t_gt[0])
    face_mesh = _open_face_mesh()
    session.fase = "MISURA"
    idx = 0
    n_face = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t_vid = idx / fps
            idx += 1
            h, w = frame.shape[:2]
            results = face_mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            if results.multi_face_landmarks:
                xy = landmarks_to_xy(results.multi_face_landmarks[0].landmark, w, h)
                rgb, _ = extract_roi_rgb(frame, xy)
                if rgb is not None:
                    n_face += 1
                    session.add_frame(t_vid, rgb, roi_centroid(xy), interocular_distance(xy))
            else:
                session.face_lost()
            hr_ref = float("nan")
            if t_gt is not None:
                hr_ref = reference_hr_in_window(t_gt, hr_gt, t_vid - WINDOW_HR_S, t_vid)
            # tempo del video come asse temporale (t_unix_s = secondi dall'inizio del video)
            session.maybe_write_row(t_vid, t_vid, t_vid, hr_ref)
    finally:
        cap.release()
        face_mesh.close()
    LOG.info("Video elaborato: %d frame, %d con volto rilevato.", idx, n_face)
    if n_face == 0:
        LOG.warning("Nessun volto rilevato nel video: nessuna stima possibile.")


def build_arg_parser():
    p = argparse.ArgumentParser(description="SYNAPSE MVP v5 - validazione HR da webcam (FAST 2027)")
    p.add_argument("--id", help="codice pseudonimo del partecipante (es. S01)")
    p.add_argument("--camera", type=int, default=0, help="indice della webcam (default 0)")
    p.add_argument("--camera-auto", action="store_true",
                   help="lascia attivi auto-esposizione e auto-WB (sconsigliato)")
    p.add_argument("--esposizione", type=float, default=DEFAULT_EXPOSURE,
                   help="valore di CAP_PROP_EXPOSURE (DirectShow: -6 = 15,6 ms)")
    p.add_argument("--wb", type=float, default=DEFAULT_WB_KELVIN, help="temperatura WB in kelvin")
    p.add_argument("--impostazioni-driver", action="store_true",
                   help="apre la finestra del driver webcam (fallback per il blocco manuale)")
    p.add_argument("--mostra-hr", action="store_true",
                   help="mostra la HR webcam a schermo (solo per prove tecniche: durante lo "
                        "studio puo' condizionare la lettura del pulsossimetro)")
    p.add_argument("--senza-suono", action="store_true", help="nessun avviso sonoro alle letture")
    p.add_argument("--video", help="file video da elaborare al posto della webcam (Piano B)")
    p.add_argument("--gt", help="ground truth UBFC (ground_truth.txt o gtdump.xmp)")
    p.add_argument("--no-gui", action="store_true", help="nessuna finestra (solo con --video)")
    p.add_argument("--out", default=".", help="cartella dei file (default: cartella corrente)")
    p.add_argument("--versione", action="version", version=f"SYNAPSE MVP {__version__}")
    return p


def main(argv=None):
    args = build_arg_parser().parse_args(argv)
    pid = args.id or input("ID partecipante pseudonimo (es. S01): ").strip() or "S00"
    pid = _validate_id(pid)
    os.makedirs(args.out, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(args.out, f"synapse_mvp_{pid}_{stamp}")
    _setup_logging(base + ".log")
    _log_environment()
    LOG.info("Sessione %s | CSV webcam: %s.csv", stamp, base)
    with open(base + ".csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()

        class _FlushingWriter:
            def __init__(self, w, fh):
                self.w, self.fh = w, fh

            def writerow(self, row):
                self.w.writerow(row)
                self.fh.flush()

        session = Session(_FlushingWriter(writer, f), pid, stamp)
        if args.video:
            run_video(args, session)
        else:
            ref_path = os.path.join(args.out, f"riferimento_manuale_{pid}_{stamp}.csv")
            LOG.info("Letture del pulsossimetro: %s", ref_path)
            with open(ref_path, "w", newline="", encoding="utf-8") as fr:
                rw = csv.DictWriter(fr, fieldnames=ReadingLog.COLUMNS)
                rw.writeheader()
                readings = ReadingLog(_FlushingWriter(rw, fr), pid, stamp)
                elapsed_end = None
                try:
                    elapsed_end = run_webcam(args, session, readings)
                finally:
                    missing = readings.close(elapsed_end)
                    LOG.info("Letture inserite: %d su %d (mancanti %d).", readings.n_done,
                             len(readings.marks), missing)
    LOG.info("Sessione chiusa. Dati salvati in %s.csv", base)


if __name__ == "__main__":
    main()
