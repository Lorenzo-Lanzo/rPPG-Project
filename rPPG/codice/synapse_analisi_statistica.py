#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SYNAPSE - Analisi statistica della validazione HR (FAST 2027) - v5.0
====================================================================

Due comandi:

  python synapse_analisi_statistica.py validazione --dati CARTELLA [--out CARTELLA]
      Validazione della HR media a riposo stimata dalla webcam (rPPG POS) contro il
      pulsossimetro da dito letto a mano.
      * Ingressi: synapse_mvp_<ID>_<sessione>.csv (una riga al secondo) e
        riferimento_manuale_<ID>_<sessione>.csv (una riga per lettura: ogni 30 s, da 60 a 300 s).
      * Abbinamento: ogni lettura viene associata alla riga webcam della STESSA sessione con
        elapsed_s piu' vicino (entro --tolleranza-s, default 1 s). La HR webcam di quella
        riga e' calcolata sui 15 s precedenti. Le letture distano 30 s, quindi le finestre
        webcam abbinate non si sovrappongono.
      * Una sola sessione per persona: la prima (in ordine di data e ora) con almeno
        --min-letture letture abbinate (default 6 su 9). Le altre sono escluse e
        dichiarate nel riepilogo.
      * Analisi primaria (solo coppie con finestra webcam valida, SQI >= soglia): MAE,
        RMSE, MAPE, bias, limiti di accordo al 95% per misure ripetute (Bland e Altman
        2007), r di Pearson con IC 95%. IC 95% di MAE e bias con bootstrap per soggetto
        (si ricampionano le persone, non le singole letture). Test sul bias con le medie
        per soggetto (Shapiro-Wilk, poi t appaiato o Wilcoxon).
      * Criterio pre-registrato: MAE <= 5 bpm, considerato dimostrato solo se l'estremo
        superiore dell'IC 95% bootstrap del MAE e' <= 5 bpm.
      * Sensibilita': tutte le coppie con HR webcam disponibile, senza filtro SQI, e errore
        nelle coppie scartate dall'SQI (esplorativo: l'SQI separa le misure peggiori?).
      * Qualita': % di finestre valide al secondo durante la MISURA e motivi di scarto.
      * PRV webcam: solo descrittiva, ESPLORATIVA E NON VALIDATA (nessun riferimento ECG).
      Se i CSV webcam contengono gia' hr_ref_bpm (Piano B: video UBFC con ground truth),
      si usano quelle righe, una ogni 15 s (finestre non sovrapposte).

  python synapse_analisi_statistica.py demo --out CARTELLA
      Genera un dataset SINTETICO (etichettato come tale in file, titoli e filigrana) nel
      formato esatto dei CSV reali e lo fa passare per l'intera pipeline. Serve SOLO a
      verificare il codice: i suoi numeri non vanno mai riportati come risultati.

Requisiti: vedere requirements.txt.
"""

from __future__ import annotations

import argparse
import csv
import glob
import math
import os
import re
import sys
import warnings

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import synapse_mvp as sm  # noqa: E402  (stesse soglie, stesso protocollo e stessi formati)

__version__ = "5.0.0"

ALPHA = 0.05
MAX_MAE_BPM = 5.0           # criterio pre-registrato
MIN_READINGS = 6            # letture abbinate minime perche' una sessione sia analizzabile
N_BOOT = 5000
BOOT_SEED = 2027
SPACING_S = sm.WINDOW_HR_S  # spaziatura minima tra righe per finestre non sovrapposte

# Palette categoriale (ordine fisso) e inchiostri per il testo
COL1, COL2, COL3 = "#257de0", "#f47230", "#00b894"
INK, GRID, MUTED = "#222222", "#d9d9d9", "#6b6b6b"
DPI = 300
SYNTH_LABEL = "DATI SINTETICI - NON REALI"
STAMP_RE = re.compile(r"_(\d{8}_\d{6})\.csv$")


# ==============================================================================
# 1. CARICAMENTO
# ==============================================================================
def _read_many(pattern):
    files = sorted(glob.glob(pattern))
    frames = []
    for f in files:
        try:
            d = pd.read_csv(f, dtype={"sessione": str, "participant_id": str})
        except Exception as exc:
            print(f"[AVVISO] impossibile leggere {f}: {exc}")
            continue
        d["file"] = os.path.basename(f)
        frames.append(d)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _ensure_session(df):
    """Colonna 'sessione' come stringa; se manca, la ricava dal nome del file."""
    if "sessione" not in df.columns:
        df["sessione"] = np.nan
    from_name = df["file"].map(lambda f: (STAMP_RE.search(f).group(1) if STAMP_RE.search(f) else ""))
    df["sessione"] = df["sessione"].where(df["sessione"].notna() & (df["sessione"].astype(str) != ""),
                                          from_name).astype(str)
    df.loc[df["sessione"].isin(["nan", "None"]), "sessione"] = ""
    return df


def load_webcam(folder):
    df = _read_many(os.path.join(folder, "synapse_mvp_*.csv"))
    if df.empty:
        return df
    for c in ("t_unix_s", "elapsed_s", "hr_bpm", "sqi", "valid_flag", "hr_ref_bpm",
              "rmssd_prv_ms_esplorativo"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        else:
            df[c] = np.nan
    df["participant_id"] = df["participant_id"].astype(str)
    df["fase"] = df["fase"].fillna("-").astype(str) if "fase" in df.columns else "-"
    df["motivo_scarto"] = df["motivo_scarto"].fillna("").astype(str) if "motivo_scarto" in df.columns else ""
    df["valid_flag"] = df["valid_flag"].fillna(0).astype(int)
    return _ensure_session(df)


def load_manual(folder):
    """Letture del pulsossimetro; tiene anche quelle mancanti (hr_ref_bpm vuoto) per contarle."""
    df = _read_many(os.path.join(folder, "riferimento_manuale*.csv"))
    if df.empty:
        return df
    need = {"participant_id", "elapsed_s", "hr_ref_bpm"}
    if not need.issubset(df.columns):
        raise SystemExit(f"riferimento_manuale*.csv deve avere almeno le colonne {sorted(need)}")
    df["participant_id"] = df["participant_id"].astype(str)
    df["elapsed_s"] = pd.to_numeric(df["elapsed_s"], errors="coerce")
    df["hr_ref_bpm"] = pd.to_numeric(df["hr_ref_bpm"], errors="coerce")
    if "nota" not in df.columns:
        df["nota"] = ""
    df["nota"] = df["nota"].fillna("").astype(str)
    df = _ensure_session(df).dropna(subset=["elapsed_s"])
    # una correzione e' scritta dopo il valore originale: si tiene l'ultima riga
    df = df.drop_duplicates(subset=["participant_id", "sessione", "elapsed_s"], keep="last")
    return df.reset_index(drop=True)


# ==============================================================================
# 2. ABBINAMENTO LETTURE - WEBCAM E SCELTA DELLA SESSIONE
# ==============================================================================
def thin_non_overlapping(df, spacing_s=SPACING_S):
    """Per ogni file, tiene righe distanti almeno spacing_s (finestre non sovrapposte)."""
    keep = []
    for _, g in df.sort_values("elapsed_s").groupby("file"):
        last = -np.inf
        for i, e in zip(g.index, g["elapsed_s"]):
            if e - last >= spacing_s:
                keep.append(i)
                last = e
    return df.loc[keep]


PAIR_COLUMNS = ["participant_id", "sessione", "elapsed_s", "hr_ref_bpm", "hr_bpm", "valid_flag",
                "sqi", "motivo_scarto", "fonte"]


def build_pairs(web, manual, tol_s=1.0):
    """Coppie (lettura di riferimento, riga webcam). Restituisce (coppie, avvisi)."""
    pairs, notes = [], []
    if manual is not None and not manual.empty:
        groups = {k: g for k, g in web.groupby(["participant_id", "sessione"])}
        sess_by_pid = web.groupby("participant_id")["sessione"].unique().to_dict()
        for _, m in manual[manual["hr_ref_bpm"].notna()].iterrows():
            pid, ses = m["participant_id"], m["sessione"]
            if not ses:
                cand_sess = list(sess_by_pid.get(pid, []))
                if len(cand_sess) != 1:
                    notes.append(f"{pid}: lettura a {m['elapsed_s']:.0f} s senza 'sessione' e "
                                 f"{len(cand_sess)} sessioni webcam: non abbinata")
                    continue
                ses = cand_sess[0]
            g = groups.get((pid, ses))
            if g is None or g.empty:
                notes.append(f"{pid} sessione {ses}: nessun CSV webcam corrispondente")
                continue
            j = (g["elapsed_s"] - m["elapsed_s"]).abs().idxmin()
            if abs(g.at[j, "elapsed_s"] - m["elapsed_s"]) > tol_s:
                notes.append(f"{pid} sessione {ses}: nessuna riga webcam entro {tol_s:.1f} s "
                             f"dalla lettura a {m['elapsed_s']:.0f} s")
                continue
            pairs.append({"participant_id": pid, "sessione": ses, "elapsed_s": float(m["elapsed_s"]),
                          "hr_ref_bpm": float(m["hr_ref_bpm"]), "hr_bpm": g.at[j, "hr_bpm"],
                          "valid_flag": int(g.at[j, "valid_flag"]), "sqi": g.at[j, "sqi"],
                          "motivo_scarto": g.at[j, "motivo_scarto"], "fonte": "pulsossimetro"})
    gt = web[web["hr_ref_bpm"].notna()]
    if not gt.empty:
        for _, r in thin_non_overlapping(gt).iterrows():
            pairs.append({"participant_id": r["participant_id"], "sessione": r["sessione"],
                          "elapsed_s": float(r["elapsed_s"]), "hr_ref_bpm": float(r["hr_ref_bpm"]),
                          "hr_bpm": r["hr_bpm"], "valid_flag": int(r["valid_flag"]), "sqi": r["sqi"],
                          "motivo_scarto": r["motivo_scarto"], "fonte": "ground_truth_nel_csv"})
    return pd.DataFrame(pairs, columns=PAIR_COLUMNS), notes


def select_sessions(pairs, min_readings=MIN_READINGS):
    """Per ogni persona: la prima sessione con almeno min_readings coppie. Restituisce
    (dizionario pid -> sessione scelta, tabella delle sessioni con esito)."""
    rows, chosen = [], {}
    counts = pairs.groupby(["participant_id", "sessione"]).size()
    for (pid, ses), n in sorted(counts.items()):
        if pid not in chosen and n >= min_readings:
            chosen[pid] = ses
            esito = "analizzata"
        elif pid in chosen:
            esito = "esclusa: non e' la prima sessione completa"
        else:
            esito = f"esclusa: solo {n} letture abbinate (minimo {min_readings})"
        rows.append({"participant_id": pid, "sessione": ses, "coppie": int(n), "esito": esito})
    return chosen, pd.DataFrame(rows, columns=["participant_id", "sessione", "coppie", "esito"])


def _in_chosen(df, chosen):
    key = df["participant_id"].map(chosen)
    return df[key.notna() & (df["sessione"] == key)]


# ==============================================================================
# 3. STATISTICA
# ==============================================================================
def pearson_ci(r, n, conf=0.95):
    if n < 4 or not np.isfinite(r) or abs(r) >= 1:
        return np.nan, np.nan
    z = np.arctanh(r)
    se = 1 / math.sqrt(n - 3)
    q = stats.norm.ppf(1 - (1 - conf) / 2)
    return float(np.tanh(z - q * se)), float(np.tanh(z + q * se))


def bland_altman_repeated(diff, subject):
    """Limiti di accordo per misure ripetute, valore vero variabile (Bland e Altman 2007)."""
    d = pd.DataFrame({"d": diff, "s": subject}).dropna()
    n = len(d)
    groups = d.groupby("s")["d"]
    k = groups.ngroups
    bias = d["d"].mean()
    if k < 2 or n <= k:
        sd = d["d"].std(ddof=1)
        return float(bias), float(sd), float(bias - 1.96 * sd), float(bias + 1.96 * sd)
    m_i = groups.size()
    mean_i = groups.mean()
    msw = ((d["d"] - d["s"].map(mean_i)) ** 2).sum() / (n - k)
    msb = (m_i * (mean_i - bias) ** 2).sum() / (k - 1)
    divisor = (n ** 2 - (m_i ** 2).sum()) / ((k - 1) * n)
    var_between = max(0.0, (msb - msw) / divisor)
    sd = math.sqrt(var_between + msw)
    return float(bias), float(sd), float(bias - 1.96 * sd), float(bias + 1.96 * sd)


def paired_test(diff):
    """Shapiro-Wilk sulle differenze, poi t appaiato (se normali) o Wilcoxon."""
    d = np.asarray(diff, float)
    d = d[np.isfinite(d)]
    out = {"n": len(d), "shapiro_W": np.nan, "shapiro_p": np.nan, "test": "", "stat": np.nan, "p": np.nan}
    if len(d) < 3:
        out["test"] = "dati insufficienti"
        return out
    out["shapiro_W"], out["shapiro_p"] = (float(v) for v in stats.shapiro(d))
    if out["shapiro_p"] >= ALPHA:
        res = stats.ttest_1samp(d, 0.0)
        out.update(test="t di Student appaiato", stat=float(res.statistic), p=float(res.pvalue))
    else:
        res = stats.wilcoxon(d)
        out.update(test="Wilcoxon per dati appaiati", stat=float(res.statistic), p=float(res.pvalue))
    return out


def mean_ci_t(x, conf=0.95):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return np.nan, np.nan
    h = stats.t.ppf(1 - (1 - conf) / 2, len(x) - 1) * x.std(ddof=1) / math.sqrt(len(x))
    return float(x.mean() - h), float(x.mean() + h)


def cluster_bootstrap(diff, subject, n_boot=N_BOOT, seed=BOOT_SEED, conf=0.95):
    """IC percentile di MAE e bias ricampionando le PERSONE (con le loro letture).

    Restituisce {"MAE": (inf, sup), "bias": (inf, sup)}. MAE e bias del campione
    bootstrap sono calcolati sulle letture raggruppate, come nel campione originale.
    """
    d = pd.DataFrame({"d": diff, "s": subject}).dropna()
    g = d.groupby("s")["d"]
    sum_abs = g.apply(lambda v: np.abs(v).sum()).to_numpy()
    sum_d = g.sum().to_numpy()
    cnt = g.size().to_numpy()
    k = len(cnt)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, k, size=(n_boot, k))
    n_b = cnt[idx].sum(axis=1)
    mae_b = sum_abs[idx].sum(axis=1) / n_b
    bias_b = sum_d[idx].sum(axis=1) / n_b
    q = [100 * (1 - conf) / 2, 100 * (1 - (1 - conf) / 2)]
    return {"MAE": tuple(float(v) for v in np.percentile(mae_b, q)),
            "bias": tuple(float(v) for v in np.percentile(bias_b, q))}


def criterion_verdict(mae, mae_ci_hi, limit=MAX_MAE_BPM):
    if mae_ci_hi <= limit:
        return "SODDISFATTO (estremo superiore dell'IC 95% del MAE <= 5 bpm)"
    if mae <= limit:
        return "NON DIMOSTRATO (MAE <= 5 bpm, ma l'IC 95% supera 5 bpm: stima imprecisa)"
    return "NON SODDISFATTO (MAE > 5 bpm)"


def _agreement(sub):
    d = (sub["hr_bpm"] - sub["hr_ref_bpm"]).to_numpy(float)
    return {"n": int(len(d)), "MAE": float(np.mean(np.abs(d))) if len(d) else np.nan,
            "bias": float(np.mean(d)) if len(d) else np.nan}


# ==============================================================================
# 4. VALIDAZIONE HR
# ==============================================================================
def validation_analysis(web, manual, out_dir, tol_s=1.0, min_readings=MIN_READINGS, synthetic=False):
    os.makedirs(out_dir, exist_ok=True)
    pairs_all, notes = build_pairs(web, manual, tol_s)
    if pairs_all.empty:
        raise SystemExit("Nessuna coppia lettura-webcam: controllare i file riferimento_manuale*.csv "
                         "e la colonna 'sessione'.")
    chosen, sessions = select_sessions(pairs_all, min_readings)
    if not chosen:
        raise SystemExit(f"Nessuna sessione con almeno {min_readings} letture abbinate.")
    pairs = _in_chosen(pairs_all, chosen).copy()
    pairs["diff"] = pairs["hr_bpm"] - pairs["hr_ref_bpm"]
    pairs["abs_err"] = pairs["diff"].abs()
    pairs["media"] = (pairs["hr_bpm"] + pairs["hr_ref_bpm"]) / 2
    valid = pairs[(pairs["valid_flag"] == 1) & pairs["hr_bpm"].notna()]
    if len(valid) < 3 or valid["participant_id"].nunique() < 2:
        raise SystemExit(f"Coppie valide insufficienti ({len(valid)}) per l'analisi primaria.")

    # letture previste, inserite, abbinate, valide (per persona, sessione scelta)
    cov = pd.DataFrame({"participant_id": sorted(chosen)})
    cov["sessione"] = cov["participant_id"].map(chosen)
    if manual is not None and not manual.empty:
        man_c = _in_chosen(manual, chosen)
        cov["letture_previste"] = cov["participant_id"].map(man_c.groupby("participant_id").size())
        cov["letture_inserite"] = cov["participant_id"].map(
            man_c[man_c["hr_ref_bpm"].notna()].groupby("participant_id").size())
    else:
        cov["letture_previste"] = np.nan
        cov["letture_inserite"] = np.nan
    cov["coppie_abbinate"] = cov["participant_id"].map(pairs.groupby("participant_id").size())
    cov["coppie_valide"] = cov["participant_id"].map(valid.groupby("participant_id").size())
    cov = cov.fillna({"coppie_abbinate": 0, "coppie_valide": 0})
    cov["pct_valide"] = 100 * cov["coppie_valide"] / cov["coppie_abbinate"].where(cov["coppie_abbinate"] > 0)

    # qualita' al secondo durante la misura (sessioni scelte)
    web_c = _in_chosen(web, chosen)
    web_m = web_c[web_c["fase"] == "MISURA"]
    reasons = {}
    for mot in web_m.loc[web_m["valid_flag"] == 0, "motivo_scarto"]:
        for r in (mot.split("+") if mot else ["SQI sotto soglia"]):
            reasons[r] = reasons.get(r, 0) + 1
    n_sec = int(len(web_m))
    reason_tab = pd.DataFrame(sorted(reasons.items(), key=lambda kv: -kv[1]),
                              columns=["motivo", "secondi"])
    reason_tab["pct_dei_secondi_di_misura"] = 100 * reason_tab["secondi"] / max(n_sec, 1)

    r, p_r = stats.pearsonr(valid["hr_ref_bpm"], valid["hr_bpm"])
    r_lo, r_hi = pearson_ci(r, len(valid))
    bias, sd_rm, loa_lo, loa_hi = bland_altman_repeated(valid["diff"], valid["participant_id"])
    boot = cluster_bootstrap(valid["diff"].to_numpy(), valid["participant_id"].to_numpy())
    subj = valid.groupby("participant_id").agg(hr_web=("hr_bpm", "mean"), hr_ref=("hr_ref_bpm", "mean"),
                                               diff=("diff", "mean"), mae=("abs_err", "mean"),
                                               n_coppie=("diff", "size"))
    t_subj = paired_test(subj["diff"])
    bias_ci_t = mean_ci_t(subj["diff"])
    mae = float(valid["abs_err"].mean())
    all_avail = pairs[pairs["hr_bpm"].notna()]
    rejected = pairs[(pairs["valid_flag"] == 0) & pairs["hr_bpm"].notna()]
    s = {
        "persone_analizzate": int(len(chosen)),
        "sessioni": sessions,
        "avvisi_abbinamento": notes,
        "letture_previste": float(cov["letture_previste"].sum()),
        "letture_inserite": float(cov["letture_inserite"].sum()),
        "coppie_abbinate": int(len(pairs)), "coppie_valide": int(len(valid)),
        "pct_coppie_valide": float(100 * len(valid) / len(pairs)),
        "secondi_misura": n_sec, "pct_secondi_validi": float(100 * web_m["valid_flag"].mean()) if n_sec else np.nan,
        "MAE_bpm": mae, "MAE_IC95_boot": boot["MAE"],
        "RMSE_bpm": float(np.sqrt((valid["diff"] ** 2).mean())),
        "MAPE_pct": float(100 * (valid["abs_err"] / valid["hr_ref_bpm"]).mean()),
        "bias_bpm": bias, "bias_IC95_boot": boot["bias"], "bias_IC95_t_soggetti": bias_ci_t,
        "SD_diff_misure_ripetute": sd_rm, "LoA_inf": loa_lo, "LoA_sup": loa_hi,
        "LoA_ingenui_inf": float(valid["diff"].mean() - 1.96 * valid["diff"].std(ddof=1)),
        "LoA_ingenui_sup": float(valid["diff"].mean() + 1.96 * valid["diff"].std(ddof=1)),
        "r_pearson": float(r), "p_pearson": float(p_r), "r_IC95": (r_lo, r_hi),
        "test_bias_soggetti": t_subj,
        "criterio_H1": criterion_verdict(mae, boot["MAE"][1]),
        "sensibilita_tutte": _agreement(all_avail),
        "coppie_scartate_SQI": _agreement(rejected),
    }
    prv = web_m[(web_m["valid_flag"] == 1) & web_m["rmssd_prv_ms_esplorativo"].notna()]
    prv_tab = prv.groupby("participant_id")["rmssd_prv_ms_esplorativo"].agg(
        mediana_rmssd_prv_ms="median", secondi_con_stima="size")
    s["prv_persone_con_stima"] = int(len(prv_tab))

    tag = f"{SYNTH_LABEL}: " if synthetic else ""
    _plot_bland_altman(valid, s, os.path.join(out_dir, "01_bland_altman_hr.png"), tag)
    _plot_scatter(valid, s, os.path.join(out_dir, "02_scatter_hr.png"), tag)
    _plot_box_subjects(valid, os.path.join(out_dir, "03_errore_per_soggetto.png"), tag)
    _plot_coverage(cov, os.path.join(out_dir, "04_letture_valide_per_soggetto.png"), tag)
    _plot_reasons(reason_tab, n_sec, os.path.join(out_dir, "05_motivi_di_scarto.png"), tag)
    _plot_valid_vs_rejected(pairs, os.path.join(out_dir, "06_errore_valide_vs_scartate.png"), tag)
    pairs.to_csv(os.path.join(out_dir, "coppie_letture_webcam.csv"), index=False)
    subj.to_csv(os.path.join(out_dir, "medie_per_soggetto.csv"))
    cov.to_csv(os.path.join(out_dir, "letture_per_soggetto.csv"), index=False)
    sessions.to_csv(os.path.join(out_dir, "sessioni_incluse_escluse.csv"), index=False)
    reason_tab.to_csv(os.path.join(out_dir, "motivi_di_scarto.csv"), index=False)
    prv_tab.to_csv(os.path.join(out_dir, "prv_esplorativa_NON_VALIDATA.csv"))
    _write_validation_report(s, os.path.join(out_dir, "riepilogo_validazione.txt"), synthetic)
    return s


def _fmt_ci(ci, nd=2, sign=False):
    f = f"{{:{'+' if sign else ''}.{nd}f}}"
    return f"[{f.format(ci[0])}; {f.format(ci[1])}]"


def _write_validation_report(s, path, synthetic):
    t = s["test_bias_soggetti"]
    sens, rej = s["sensibilita_tutte"], s["coppie_scartate_SQI"]
    excl = s["sessioni"][s["sessioni"]["esito"] != "analizzata"]
    lines = [
        "=" * 76,
        "SYNAPSE v5 - VALIDAZIONE HR WEBCAM (rPPG POS) vs PULSOSSIMETRO (FAST 2027)",
        ("ATTENZIONE: " + SYNTH_LABEL + " - SOLO VERIFICA DEL CODICE") if synthetic else "Dati reali",
        "=" * 76,
        f"Soglia SQI (minimo dei sotto-indici) : {sm.SQI_THRESHOLD:.2f}",
        f"Persone analizzate                   : {s['persone_analizzate']}",
        f"Letture previste / inserite          : {s['letture_previste']:.0f} / {s['letture_inserite']:.0f}",
        f"Coppie abbinate / con finestra valida: {s['coppie_abbinate']} / {s['coppie_valide']} "
        f"({s['pct_coppie_valide']:.1f}%)",
        f"Secondi di MISURA validi (SQI)       : {s['pct_secondi_validi']:.1f}% di {s['secondi_misura']}",
        "-" * 76,
        "ANALISI PRIMARIA (coppie con finestra webcam valida)",
        f"MAE                                  : {s['MAE_bpm']:.2f} bpm  IC95 bootstrap per soggetto "
        f"{_fmt_ci(s['MAE_IC95_boot'])}",
        f"RMSE                                 : {s['RMSE_bpm']:.2f} bpm",
        f"MAPE                                 : {s['MAPE_pct']:.2f} %",
        f"Bias (webcam - pulsossimetro)        : {s['bias_bpm']:+.2f} bpm  IC95 bootstrap "
        f"{_fmt_ci(s['bias_IC95_boot'], sign=True)}; IC95 t sulle medie per soggetto "
        f"{_fmt_ci(s['bias_IC95_t_soggetti'], sign=True)}",
        f"LoA 95% misure ripetute (BA 2007)    : [{s['LoA_inf']:+.2f}; {s['LoA_sup']:+.2f}] bpm",
        f"LoA 95% ingenui (solo confronto)     : [{s['LoA_ingenui_inf']:+.2f}; {s['LoA_ingenui_sup']:+.2f}] bpm",
        f"r di Pearson                         : {s['r_pearson']:.3f} (IC95 {s['r_IC95'][0]:.3f}-"
        f"{s['r_IC95'][1]:.3f}; p = {s['p_pearson']:.3g})",
        "Bias sulle medie per soggetto (unita' statistica = persona):",
        f"  Shapiro-Wilk W = {t['shapiro_W']:.3f}, p = {t['shapiro_p']:.3g}",
        f"  {t['test']}: statistica = {t['stat']:.3f}, p = {t['p']:.3g}, n = {t['n']}",
        f"CRITERIO PRE-REGISTRATO H1 (MAE <= {MAX_MAE_BPM:.0f} bpm): {s['criterio_H1']}",
        "-" * 76,
        "SENSIBILITA' ED ESPLORATIVE",
        f"Tutte le coppie con HR webcam, senza filtro SQI: n = {sens['n']}, MAE {sens['MAE']:.2f} bpm, "
        f"bias {sens['bias']:+.2f} bpm",
        f"Solo coppie scartate dall'SQI: n = {rej['n']}"
        + (f", MAE {rej['MAE']:.2f} bpm, bias {rej['bias']:+.2f} bpm" if rej["n"] else ""),
        f"PRV webcam (RMSSD_PRV): stima disponibile per {s['prv_persone_con_stima']} persone; "
        "ESPLORATIVA, NON VALIDATA",
        "  (nessun ECG di riferimento: i valori non vanno interpretati come HRV).",
        "-" * 76,
        f"Sessioni escluse: {len(excl)}",
    ]
    for _, e in excl.iterrows():
        lines.append(f"  {e['participant_id']} sessione {e['sessione']}: {e['esito']}")
    if s["avvisi_abbinamento"]:
        lines.append(f"Avvisi di abbinamento: {len(s['avvisi_abbinamento'])}")
        lines += [f"  {a}" for a in s["avvisi_abbinamento"]]
    lines += ["Nota: r misura l'associazione, non l'accordo; il giudizio si basa su MAE, bias e LoA.",
              "=" * 76]
    text = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(text)


# ==============================================================================
# 5. GRAFICI (300 DPI)
# ==============================================================================
def _style(ax, title, xlabel, ylabel, tag):
    full = f"{SYNTH_LABEL}\n{title}" if tag else title
    ax.set_title(full, fontsize=10.5, fontweight="bold", color=INK, loc="left")
    ax.set_xlabel(xlabel, fontsize=9.5, color=INK)
    ax.set_ylabel(ylabel, fontsize=9.5, color=INK)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=INK, labelsize=8.5)


def _watermark(fig, tag):
    if tag:
        fig.text(0.5, 0.5, SYNTH_LABEL, fontsize=26, color="#c8c8c8", alpha=0.45,
                 ha="center", va="center", rotation=25, zorder=0)


def _save(fig, path, tag):
    _watermark(fig, tag)
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)


def _plot_bland_altman(valid, s, path, tag):
    fig, ax = plt.subplots(figsize=(7.5, 5.0))
    ax.scatter(valid["media"], valid["diff"], s=34, color=COL1, alpha=0.75, edgecolor="white",
               linewidth=0.8, label=f"Coppie valide (n = {len(valid)}, {s['persone_analizzate']} persone)")
    ax.axhline(s["bias_bpm"], color=INK, linewidth=1.6, label=f"Bias {s['bias_bpm']:+.2f} bpm")
    for v, lab in ((s["LoA_sup"], "LoA 95% (misure ripetute)"), (s["LoA_inf"], None)):
        ax.axhline(v, color=COL2, linestyle="--", linewidth=1.4, label=lab)
        ax.annotate(f"{v:+.2f}", xy=(1.0, v), xycoords=("axes fraction", "data"), xytext=(4, 0),
                    textcoords="offset points", va="center", fontsize=8.5, color=INK)
    ax.axhline(0, color=MUTED, linestyle=":", linewidth=1)
    _style(ax, "Bland-Altman: HR webcam (rPPG POS) vs pulsossimetro",
           "Media delle due misure (bpm)", "Differenza webcam - pulsossimetro (bpm)", tag)
    ax.legend(fontsize=8.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3)
    _save(fig, path, tag)


def _plot_scatter(valid, s, path, tag):
    fig, ax = plt.subplots(figsize=(6.2, 6.0))
    lo = min(valid["hr_ref_bpm"].min(), valid["hr_bpm"].min()) - 4
    hi = max(valid["hr_ref_bpm"].max(), valid["hr_bpm"].max()) + 4
    ax.plot([lo, hi], [lo, hi], color=MUTED, linestyle="--", linewidth=1.2, label="Identita' y = x")
    ax.scatter(valid["hr_ref_bpm"], valid["hr_bpm"], s=34, color=COL1, alpha=0.75, edgecolor="white",
               linewidth=0.8, label="Coppie valide")
    txt = (f"n = {len(valid)}\nr = {s['r_pearson']:.3f}\n"
           f"MAE = {s['MAE_bpm']:.2f} bpm\nRMSE = {s['RMSE_bpm']:.2f} bpm")
    ax.text(0.04, 0.96, txt, transform=ax.transAxes, va="top", fontsize=9, color=INK,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor=GRID))
    ax.set_xlim(lo, hi)
    ax.set_ylim(lo, hi)
    ax.set_aspect("equal", adjustable="box")
    _style(ax, "HR webcam vs HR pulsossimetro", "HR pulsossimetro (bpm)", "HR webcam rPPG POS (bpm)", tag)
    ax.legend(fontsize=8.5, frameon=False, loc="lower right")
    _save(fig, path, tag)


def _plot_box_subjects(valid, path, tag):
    subjects = sorted(valid["participant_id"].unique())
    data = [valid.loc[valid["participant_id"] == sj, "abs_err"].to_numpy() for sj in subjects]
    fig, ax = plt.subplots(figsize=(max(7.0, 0.5 * len(subjects) + 2), 4.6))
    ax.boxplot(data, tick_labels=subjects, patch_artist=True, widths=0.6,
               boxprops=dict(facecolor="#d6e6fa", edgecolor=COL1), medianprops=dict(color=INK, linewidth=1.6),
               whiskerprops=dict(color=COL1), capprops=dict(color=COL1),
               flierprops=dict(marker="o", markersize=4, markerfacecolor=COL1, markeredgecolor="white"))
    ax.axhline(MAX_MAE_BPM, color=COL2, linestyle="--", linewidth=1.2, label="5 bpm (criterio sul MAE)")
    top = max(MAX_MAE_BPM, max((float(np.max(v)) for v in data if len(v)), default=MAX_MAE_BPM))
    ax.set_ylim(0, top * 1.35)
    _style(ax, "Errore assoluto HR per partecipante", "Partecipante (codice pseudonimo)",
           "|HR webcam - HR pulsossimetro| (bpm)", tag)
    ax.legend(fontsize=8.5, frameon=False, loc="upper left", ncol=1)
    plt.setp(ax.get_xticklabels(), rotation=45 if len(subjects) > 10 else 0)
    _save(fig, path, tag)


def _plot_coverage(cov, path, tag):
    cov = cov.sort_values("participant_id")
    fig, ax = plt.subplots(figsize=(max(7.0, 0.5 * len(cov) + 2), 4.2))
    vals = cov["pct_valide"].fillna(0).to_numpy()
    ax.bar(cov["participant_id"], vals, color=COL1, width=0.65, edgecolor="white", linewidth=2)
    ax.set_ylim(0, 112)
    for x, v, nv, na in zip(cov["participant_id"], vals, cov["coppie_valide"], cov["coppie_abbinate"]):
        ax.text(x, v + 1.5, f"{int(nv)}/{int(na)}", ha="center", fontsize=7.5, color=INK)
    _style(ax, f"Letture con finestra webcam valida (SQI >= {sm.SQI_THRESHOLD:.2f})",
           "Partecipante", "Letture valide (%)", tag)
    plt.setp(ax.get_xticklabels(), rotation=45 if len(cov) > 10 else 0)
    _save(fig, path, tag)


def _plot_reasons(reason_tab, n_sec, path, tag):
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    if reason_tab.empty:
        ax.text(0.5, 0.5, "Nessun secondo scartato durante la misura", ha="center", va="center",
                transform=ax.transAxes, fontsize=10, color=INK)
        ax.set_xticks([])
        ax.set_yticks([])
    else:
        rt = reason_tab.iloc[::-1]
        ax.barh(rt["motivo"], rt["pct_dei_secondi_di_misura"], color=COL2, height=0.55,
                edgecolor="white", linewidth=2)
        for y, v in zip(rt["motivo"], rt["pct_dei_secondi_di_misura"]):
            ax.text(v + 0.3, y, f"{v:.1f}%", va="center", fontsize=8.5, color=INK)
        ax.set_xlim(0, max(5.0, rt["pct_dei_secondi_di_misura"].max() * 1.25))
    _style(ax, f"Motivi di scarto durante la misura ({n_sec} secondi)",
           "Secondi scartati (% dei secondi di misura; un secondo puo' avere piu' motivi)", "", tag)
    _save(fig, path, tag)


def _plot_valid_vs_rejected(pairs, path, tag):
    fig, ax = plt.subplots(figsize=(6.0, 4.4))
    groups = [("Finestra valida", pairs[(pairs["valid_flag"] == 1) & pairs["hr_bpm"].notna()], COL1),
              ("Scartata dall'SQI", pairs[(pairs["valid_flag"] == 0) & pairs["hr_bpm"].notna()], COL2)]
    rng = np.random.default_rng(0)
    labels = []
    for i, (lab, g, col) in enumerate(groups):
        v = g["abs_err"].to_numpy()
        labels.append(f"{lab}\n(n = {len(v)})")
        if len(v):
            ax.scatter(i + rng.uniform(-0.12, 0.12, len(v)), v, s=22, color=col, alpha=0.7,
                       edgecolor="white", linewidth=0.6)
            ax.plot([i - 0.25, i + 0.25], [np.median(v)] * 2, color=INK, linewidth=2)
    ax.set_xticks([0, 1], labels)
    ax.set_xlim(-0.6, 1.6)
    _style(ax, "Errore nelle letture valide e scartate (esplorativo)", "",
           "|HR webcam - HR pulsossimetro| (bpm)", tag)
    _save(fig, path, tag)


# ==============================================================================
# 6. DATASET SINTETICO PER LA VERIFICA DEL CODICE
# ==============================================================================
def make_synthetic_dataset(folder, seed=2027, n_subjects=12, bias_bpm=0.8):
    """Scrive CSV SINTETICI nel formato reale (synapse_mvp + ReadingLog).

    Casi inclusi apposta: S03 ha una prima sessione interrotta (1 lettura) da escludere;
    S05 ha una lettura mancante; S07 ha una lettura corretta (vale il secondo valore).
    """
    rng = np.random.default_rng(seed)
    os.makedirs(folder, exist_ok=True)
    marks = sm.reading_marks()
    truth = {}
    for s in range(1, n_subjects + 1):
        pid = f"S{s:02d}"
        base_hr = rng.normal(72, 9)
        phase = rng.uniform(0, 2 * np.pi)
        hr_true = lambda tt, b=base_hr, ph=phase: b + 3.0 * np.sin(2 * np.pi * tt / 120 + ph)  # noqa: E731
        sessions = [("20270104_101500", 75.0)] if pid == "S03" else []
        sessions.append((f"202701{5 + s % 3:02d}_{9 + s % 8:02d}3000", 320.0))
        for ses, dur in sessions:
            with open(os.path.join(folder, f"synapse_mvp_{pid}_{ses}.csv"), "w", newline="",
                      encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=sm.CSV_COLUMNS)
                w.writeheader()
                for e in np.arange(1.37, dur, 1.0):
                    valid = rng.random() < 0.85
                    hr_win = float(np.mean(hr_true(np.linspace(e - 15, e, 31))))
                    hr_web = hr_win + bias_bpm + rng.normal(0, 2.0) + (0 if valid else rng.normal(0, 9))
                    w.writerow({
                        "timestamp_iso": pd.Timestamp(1.8e9 + e, unit="s").isoformat(timespec="milliseconds"),
                        "t_unix_s": f"{1.8e9 + e:.3f}", "elapsed_s": f"{e:.3f}", "sessione": ses,
                        "participant_id": pid, "fase": sm.protocol_phase(e),
                        "hr_bpm": f"{hr_web:.2f}", "sqi": f"{0.75 if valid else 0.3:.3f}",
                        "valid_flag": int(valid),
                        "motivo_scarto": "" if valid else rng.choice(["movimento", "SNR", "luce", "movimento+SNR"]),
                        "rmssd_prv_ms_esplorativo": f"{rng.normal(45, 10):.2f}" if valid else "",
                    })
            with open(os.path.join(folder, f"riferimento_manuale_{pid}_{ses}.csv"), "w", newline="",
                      encoding="utf-8") as fr:
                rw = csv.DictWriter(fr, fieldnames=sm.ReadingLog.COLUMNS)
                rw.writeheader()
                log = sm.ReadingLog(rw, pid, ses, marks)
                for i, m in enumerate(marks):
                    if m > dur:
                        break
                    if pid == "S05" and i == 3:
                        continue                                      # lettura mancante
                    ox = round(float(np.mean(hr_true(np.linspace(m - 6, m, 13)))) + rng.normal(0, 1.0))
                    if pid == "S07" and i == 2:
                        log.commit(ox + 10, m + 4.0)                  # prima un valore sbagliato,
                        log.commit(ox, m + 9.0)                       # poi la correzione
                    else:
                        log.commit(ox, m + rng.uniform(2, 8))
                    truth[(pid, ses, float(m))] = ox
                log.close(dur)
    return truth


# ==============================================================================
# 7. INTERFACCIA A RIGA DI COMANDO
# ==============================================================================
def main(argv=None):
    p = argparse.ArgumentParser(description="SYNAPSE v5 - analisi della validazione HR (FAST 2027)")
    sub = p.add_subparsers(dest="cmd", required=True)
    pv = sub.add_parser("validazione", help="validazione HR webcam vs pulsossimetro")
    pv.add_argument("--dati", default=".")
    pv.add_argument("--out", default="risultati_validazione")
    pv.add_argument("--tolleranza-s", type=float, default=1.0)
    pv.add_argument("--min-letture", type=int, default=MIN_READINGS)
    pd_ = sub.add_parser("demo", help="pipeline completa su dati SINTETICI (solo verifica del codice)")
    pd_.add_argument("--out", default="demo_SINTETICO")
    args = p.parse_args(argv)
    warnings.filterwarnings("ignore", category=RuntimeWarning)

    if args.cmd == "validazione":
        web = load_webcam(args.dati)
        if web.empty:
            raise SystemExit("Nessun file synapse_mvp_*.csv trovato.")
        validation_analysis(web, load_manual(args.dati), args.out, args.tolleranza_s, args.min_letture)
    else:
        data_dir = os.path.join(args.out, "input_SINTETICO")
        make_synthetic_dataset(data_dir)
        validation_analysis(load_webcam(data_dir), load_manual(data_dir),
                            os.path.join(args.out, "validazione"), synthetic=True)


if __name__ == "__main__":
    main()
