# SYNAPSE v5 — Rapporto sul codice e sui test

Versione 5.0 · 17/12/2026 · Codice v5.0.0 · Ambiente: Windows 11, Python 3.12.10

Questo documento descrive il codice della versione 5. Elenca le modifiche rispetto alla versione 4 e riporta l'output **reale** dei test. Distingue con chiarezza ciò che è stato verificato da ciò che non lo è ancora. SYNAPSE è un prototipo di ricerca scolastico: **non** è un dispositivo medico o diagnostico e **non** rileva emozioni o menzogne.

## 1. Perché la versione 5

Le scelte sono state rettificate per restare realistici rispetto alla scadenza del 15/01/2027:

| Aspetto | Versione 4 | Versione 5 |
|---|---|---|
| Riferimento | Polar H10 (ECG, intervalli RR) + pulsossimetro | **Solo pulsossimetro da dito**, letto a mano ogni 30 s |
| Esito primario | Validazione HR + Δ ln RMSSD nel cross-over | **Accordo della HR media a riposo** tra webcam (rPPG POS) e pulsossimetro |
| HRV | RMSSD confermativo dalla Polar | RMSSD_PRV e SDNN_PRV da webcam **solo esplorativi, non validati**: senza ECG non si dichiara validata l'HRV |
| Disegno | Cross-over di Williams a 3 condizioni, N = 18 | Within-subject semplice a riposo, una sessione di circa 5 minuti di registrazione; **N = 10–15 adulti** |
| Luce | Luxmetro previsto | Nessun luxmetro: condizioni standard (stanza chiusa, tende chiuse, luce frontale uniforme e diffusa), dichiarate nei limiti |
| Rientro a scuola | 07/01/2027 | 07/01/2027, con richiesta del certificato di iscrizione lo stesso giorno |

La versione 4 resta intatta nella cartella `DEFINITIVO_v4` come archivio.

## 2. File della cartella `codice`

| File | Righe | Ruolo |
|---|---|---|
| `synapse_mvp.py` | 957 | Acquisizione dalla webcam (o da video), stima della HR, SQI, inserimento delle letture del pulsossimetro, scrittura dei CSV |
| `synapse_analisi_statistica.py` | 628 | Abbinamento letture–webcam, analisi di validazione, grafici, dataset sintetico dimostrativo |
| `test_synapse.py` | 430 | 23 test automatici su segnali sintetici |
| `requirements.txt` | — | Versioni fisse delle librerie |
| `rapporto_test_output.txt` | — | Output reale dell'ultima esecuzione dei test |

`polar_h10_logger.py` **non** fa parte della versione 5, e la libreria `bleak` è stata tolta da `requirements.txt`.

## 3. Che cosa fa `synapse_mvp.py`

### 3.1 Elaborazione del segnale (invariata rispetto alla v4)

- Rilevamento del volto con MediaPipe e media del colore della pelle su regioni di fronte e guance.
- Ricampionamento a 30 Hz sui tempi reali dei frame.
- Algoritmo POS (Wang et al. 2017) su finestre di 1,6 s.
- Filtro Butterworth di ordine 2 tra 0,7 e 3,5 Hz, in forma SOS, applicato avanti e indietro.
- HR dallo spettro di Welch su finestre di 15 s, con interpolazione parabolica del picco.
- SNR secondo de Haan e Jeanne (2013).
- **SQI** = minimo di tre sotto-indici: movimento normalizzato sulla distanza interoculare, stabilità della luce, SNR. Una finestra è valida se SQI ≥ 0,50 e non ci sono buchi tra frame. Le soglie sono `SQI_THRESHOLD = 0.50`, `MAX_MOTION_IOD = 0.03`, `MAX_LUMA_STD_RATIO = 0.05` e `MIN_SNR_DB = 0.0`, e vanno congelate dopo il pilota.
- PRV esplorativa (RMSSD_PRV, SDNN_PRV) con la regola sicura sugli intervalli anomali: si marcano, non si concatenano.

### 3.2 Protocollo della sessione (nuovo nella v5)

- **Fasi:** PREPARAZIONE (prima del tasto `s`) → STABILIZZAZIONE (0–60 s) → MISURA (60–300 s) → FINE.
- **Letture del pulsossimetro:** 9 letture, una ogni 30 s da 60 a 300 s. All'istante giusto compaiono un avviso sonoro e un banner arancione. L'operatore digita il valore sul tastierino e preme Invio.
  - Si accettano solo valori tra 30 e 220 bpm, entro 20 s dall'avviso.
  - Un secondo valore per la stessa lettura viene registrato come "correzione".
  - Alla chiusura, le letture mancanti vengono scritte come "non inserita" oppure "non raggiunta (sessione chiusa prima)".
- **Cieco dell'operatore:** la HR stimata dalla webcam **non viene mai mostrata**, in nessuna fase, salvo l'opzione `--mostra-hr`, da usare solo per le prove e la demo. Così chi legge il pulsossimetro non può essere influenzato.
- **File prodotti per ogni sessione**, legati dallo stesso codice di sessione `AAAAMMGG_hhmmss`:
  - `synapse_mvp_<ID>_<sessione>.csv`, una riga al secondo;
  - `synapse_mvp_<ID>_<sessione>.log`, con le impostazioni della webcam e gli eventi;
  - `riferimento_manuale_<ID>_<sessione>.csv`, una riga per lettura.
- **Tasti:** `s` avvio, cifre + Invio per le letture, Backspace per correggere, Esc per annullare la digitazione, `m` marcatore, `q` uscita.

### 3.3 Che cosa è stato tolto rispetto alla v4 e perché

| Tolto | Motivo |
|---|---|
| Baseline robusta e colonne `z_*` | Servivano al confronto tra condizioni del cross-over, che non c'è più |
| Guida al respiro e pacemaker visivo | Le condizioni B e A (respiro lento, compito) non fanno più parte dello studio |
| Opzioni `--condizione` e `--calibrazione-s` | Una sola condizione: riposo |
| Logger della Polar H10 e `bleak` | Riferimento ECG non usato nella v5 |

## 4. Che cosa fa `synapse_analisi_statistica.py`

- **Abbinamento:** ogni lettura del pulsossimetro viene associata alla riga webcam della **stessa sessione** con `elapsed_s` più vicino, entro 1 s (`--tolleranza-s`). La HR webcam di quella riga è la stima sui 15 s precedenti.
- **Scelta della sessione:** per ogni persona si analizza la prima sessione con almeno 6 letture abbinate (`--min-letture`). Le altre sessioni sono elencate come escluse, con il motivo.
- **Analisi primaria** sulle coppie con finestra webcam valida:
  - MAE con IC 95% bootstrap per soggetto (5000 ricampionamenti, seme 2027);
  - criterio H1: MAE ≤ 5 bpm. L'esito è "SODDISFATTO" solo se l'estremo superiore dell'IC 95% è ≤ 5 bpm. Altrimenti è "NON DIMOSTRATO" (la stima puntuale è ≤ 5 bpm) oppure "NON SODDISFATTO".
- **Analisi secondarie:**
  - bias con IC bootstrap e IC t sulle medie per soggetto;
  - limiti di accordo al 95% per misure ripetute (Bland e Altman 2007);
  - RMSE, MAPE;
  - r di Pearson con IC;
  - test sul bias delle medie per soggetto: Shapiro-Wilk, poi t appaiato o Wilcoxon.
- **Sensibilità ed esplorative:**
  - MAE su tutte le coppie, senza filtro SQI;
  - MAE delle sole coppie scartate dall'SQI;
  - tabella della PRV marcata "NON VALIDATA".
- **Uscite:**
  - `riepilogo_validazione.txt`;
  - 6 tabelle CSV: coppie, medie per soggetto, letture per soggetto, sessioni incluse ed escluse, motivi di scarto, PRV esplorativa;
  - 6 grafici PNG: Bland-Altman, scatter, errore per soggetto, letture valide per soggetto, motivi di scarto, errore nelle letture valide e scartate.
- **Piano B:** se un CSV webcam contiene già `hr_ref_bpm` (modalità `--video --gt`), quelle righe vengono usate come coppie dopo averle diradate a finestre di 15 s non sovrapposte.
- **`demo`:** genera un dataset **SINTETICO** di 12 persone e lo analizza. I file portano la scritta "DATI SINTETICI". Serve solo a verificare il codice e **non** va nel fascicolo.

## 5. Risultati reali dei test

Comando: `python test_synapse.py`. L'output completo è in `rapporto_test_output.txt`.

**Ambiente:**
- Python 3.12.10 su Windows 11 (10.0.26300);
- numpy 1.26.4, scipy 1.17.1, pandas 3.0.6, matplotlib 3.11.2, opencv 4.11.0, mediapipe 0.10.21.

**Esito: "Ran 23 tests in 7.608s" e "OK".**

`pip check` in un ambiente pulito risponde "No broken requirements found".

Tutti i valori seguenti vengono da segnali **sintetici**, con valore vero noto.

| Verifica | Risultato reale |
|---|---|
| Filtro passa-banda | −50,4 dB a 0,2 Hz; −0,08 dB a 1,2 Hz; −28,0 dB a 6 Hz |
| Finestra pulita di 15 s | HR 72,52 bpm contro 72,29 vera (errore +0,23); SNR 7,7 dB; SQI 0,93; valida |
| HR da 50 a 120 bpm | 49,6→49,8; 64,9→65,3; 79,9→80,9; 96,6→97,6 bpm, tutte valide. 109,0→108,6 bpm con SNR −0,7 dB: **scartata**. 119,6→65,4 bpm con SNR −5,6 dB: **scartata** |
| Rumore crescente | 0,06%: SNR +6,2 dB, errore −0,46 bpm, valida. 0,15%: SNR −1,8 dB, errore +0,57, scartata. 0,30%: SNR −7,0 dB, errore +2,31, scartata |
| SNR de Haan | segnale pulito 18,7 dB; rumoroso −8,6 dB |
| Scarti dell'SQI | movimento: SQI 0,00, motivo "movimento"; luce instabile ±15%: rapporto 0,106, motivo "luce"; solo rumore: SNR −8,3 dB; buco di 0,5 s: max_gap 0,54 s; tutti non validi |
| PRV esplorativa (RMSSD vero 43,5 ms) | stimata 38,2 / 62,9 / 127,1 ms con rumore 0 / 0,02 / 0,06% |
| Battito mancato (RMSSD vero 44,8 ms) | regola sicura 45,9 ms; senza pulizia 227,7 ms |
| Cieco dell'operatore | HUD in MISURA e in PREPARAZIONE: "SEGNALE OK" senza HR; solo con `--mostra-hr`: "SEGNALE OK - HR 71.3 bpm (MISURA)" |
| Tastiera | "7a2" + Invio → 72; 4 cifre → si tengono le prime 3; 12 bpm → rifiutato (fuori da 30–220) |
| Registro delle letture | istanti previsti 60, 90, 120, 150, 180, 210, 240, 270, 300 s; 10 righe con le note "correzione", "non inserita", "non raggiunta (sessione chiusa prima)"; 7 mancanti |
| Sessione sintetica di 75 s | 74 righe, 61 valide, MAE 0,48 bpm; lettura a 60 s: riferimento 72, webcam 71,47 bpm, abbinata |
| Bland-Altman 2007 | con 1 misura per soggetto si riduce al classico (SD 2,263 = 2,263); misure ripetute SD 2,438 |
| Bootstrap per soggetto | MAE 2,10 [1,66; 2,57], riproducibile con il seme fisso |
| Pipeline completa (dataset SINTETICO, 12 persone, bias inserito +0,80 bpm) | 108 letture previste, 107 inserite, 85 coppie valide (79,4%); MAE 2,07 [1,84; 2,34]; bias +0,68 [+0,35; +1,00]; LoA [−4,38; +5,74]; r 0,949; H1 SODDISFATTO; MAE senza filtro SQI 3,27; MAE delle coppie scartate 7,90; la sessione interrotta di S03 (1 lettura) è esclusa; 6 grafici generati |

### 5.1 Prove aggiuntive eseguite fuori dai test automatici

- `python synapse_mvp.py --versione` stampa "SYNAPSE MVP 5.0.0"; `--help` funziona.
- `--video` su un video sintetico senza volto arriva alla fine con il messaggio "Video elaborato: 90 frame, 0 con volto rilevato" e l'avviso relativo. Scrive comunque il CSV e il log.
- **Percorso del Piano B** (17/12/2026), su dati **sintetici**: 5 file CSV di circa 1 minuto con `hr_ref_bpm` già compilato e nessun file di letture manuali. Il comando di validazione con `--min-letture 3` ha prodotto 25 coppie (5 per persona) e il riepilogo completo, con MAE 1,26 bpm [0,85; 1,60]. In questa modalità il riepilogo riporta "Letture previste / inserite: 0 / 0", perché non ci sono letture digitate: è corretto, e va spiegato nel fascicolo se si usa il Piano B.

## 6. Limiti noti del codice

1. **HR alte.** Nei test sintetici le finestre oltre circa 100 bpm sono state scartate per SNR basso. A 119,6 bpm la stima era sbagliata (65,4 bpm), ma è stata scartata dall'SQI. La causa probabile è che la variabilità battito per battito, fissa in millisecondi, allarga il picco dello spettro oltre la banda di ±0,1 Hz usata per l'SNR. Lo studio misura a riposo, ma il limite va dichiarato.
2. **La HR della webcam è la media degli ultimi 15 s**, mentre il pulsossimetro mostra un valore aggiornato con una sua media interna, non documentata qui. Una parte del disaccordo può venire da questa differenza.
3. **Le soglie dell'SQI non sono ancora congelate**: lo saranno dopo il pilota del 20/12.
4. **La PRV da webcam non è validata.** I test mostrano che piccoli errori nella posizione dei picchi la gonfiano molto.

## 7. Che cosa NON è ancora stato verificato

- Funzionamento con la **webcam integrata reale** del portatile del progetto: impostazioni accettate dal driver e frame rate effettivo.
- Rilevamento del volto e qualità del segnale su un **volto reale** nella stanza dello studio.
- Una **sessione completa con il pulsossimetro reale** e le letture digitate da un operatore.
- Elaborazione di **video UBFC-rPPG reali** (Piano B).
- Dati del pilota: ad oggi **0 file CSV reali**.

Queste verifiche sono nel calendario dal 17 al 21/12/2026 (documento 01, Parte C) e nella checklist A.1 (documento 04).

## 8. Comandi d'uso (PowerShell, dalla cartella `codice`)

```powershell
# Ambiente (una sola volta)
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip check

# Test
python test_synapse.py

# Sessione con un partecipante
python synapse_mvp.py --id S01 --out ..\dati

# Se il driver rifiuta esposizione e bilanciamento del bianco
python synapse_mvp.py --id S01 --out ..\dati --impostazioni-driver

# Analisi
python synapse_analisi_statistica.py validazione --dati ..\dati --out ..\risultati

# Dimostrazione su dati SINTETICI (non per il fascicolo)
python synapse_analisi_statistica.py demo --out ..\demo_sintetica
```

## 9. Impronte SHA-256 (17/12/2026)

```
8A288C6432C271DB025AB167CC4AAFFEAA2C97D3D96CB2EF3FD4ACDE4C7D9C99  synapse_mvp.py
98DC8378D4DBAE952D7029828CB922D3E617433582542C6D9CC7E1D7961ABDE6  synapse_analisi_statistica.py
B1862835EACA9B807FD94375DFD9673FAD2C1D59F51F6DDC59BA6E1A9C872F9B  test_synapse.py
655F8B9CC6E0D7F1145C259D940DCB6D18685B276AA496ECE1594AF9E9069D13  requirements.txt
```

Se dopo il pilota si cambiano le soglie, l'impronta di `synapse_mvp.py` cambia. Va ricalcolata e scritta nella pre-registrazione del 21/12 **prima** della raccolta dei dati.
