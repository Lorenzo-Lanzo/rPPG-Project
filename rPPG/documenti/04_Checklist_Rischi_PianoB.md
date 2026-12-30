# SYNAPSE — Checklist finale, matrice dei rischi e Piano B

Versione 5.0 · 17/12/2026 · Riferimenti: Protocollo v5 (documento 01), Modulo A (documento 02), Fascicolo FAST (documento 03), codice v5.0.0

Strumenti della versione 5: webcam integrata nel portatile (Windows 11, Python 3.12.10) e pulsossimetro da dito letto a mano. La fascia Polar H10 e `polar_h10_logger.py` **non** fanno parte del protocollo operativo. Non c'è il luxmetro.

## Parte A — Checklist finale

Spuntare ogni voce e annotare la data. Una voce si considera "fatta" solo se il controllo indicato è stato eseguito davvero.

### A.1 Software e preparazione (17–21/12/2026, fino al go/no-go)

| ✓ | Voce | Controllo concreto | Data |
|---|---|---|---|
| ☐ | Ambiente Python 3.12.10 creato da zero | `py -3.12 -m venv venv` → `venv\Scripts\activate` → `pip install -r requirements.txt` → `pip check` risponde "No broken requirements found" | |
| ☐ | Solo `opencv-contrib-python` installato | `pip list` non deve mostrare `opencv-python` | |
| ☐ | Versione del programma | `python synapse_mvp.py --versione` stampa "SYNAPSE MVP 5.0.0" | |
| ☐ | Test automatici superati | `python -m unittest test_synapse -v` → ultime righe "Ran 23 tests" e "OK" | |
| ☐ | Webcam: impostazioni manuali | Avvio di prova con `--id PROVA`: il file `.log` riporta per esposizione e bilanciamento del bianco i valori richiesto/accettato/riletto. Se rifiutati: `--impostazioni-driver` e blocco manuale dalla finestra del driver | |
| ☐ | MediaPipe rileva il volto nella stanza vera | Sull'HUD compare "SEGNALE OK" per la maggior parte dei 5 minuti, restando fermi | |
| ☐ | Inserimento delle letture provato | In una sessione di prova: all'avviso arancione si digita il valore e si preme Invio; `riferimento_manuale_PROVA_<sessione>.csv` contiene 9 righe | |
| ☐ | Cieco dell'operatore verificato | Senza `--mostra-hr` l'HUD non mostra mai la HR della webcam, in nessuna fase | |
| ☐ | Abbinamento verificato | `python synapse_analisi_statistica.py validazione --dati <cartella di prova> --out <cartella risultati prova>` produce `coppie_letture_webcam.csv` | |
| ☐ | Stanza standard documentata | Tende chiuse, porta chiusa, luce frontale uniforme e diffusa a circa 1 m dal volto, nessuna luce alle spalle, luci della stanza sempre nello stesso stato; foto della disposizione senza persone | |
| ☐ | Pilota (2 persone, non incluse) eseguito | Letture valide per persona e motivi di scarto annotati (20/12) | |
| ☐ | Soglie congelate | SQI_THRESHOLD, MAX_MOTION_IOD, MAX_LUMA_STD_RATIO, MIN_SNR_DB scritte nella pre-registrazione | |
| ☐ | Impronta del codice registrata | Eseguire `Get-FileHash *.py, requirements.txt -Algorithm SHA256` e copiare il risultato in `hash_codice.txt` | |
| ☐ | Ambiente congelato | `pip freeze > pip_freeze.txt` | |
| ☐ | Pre-registrazione datata | PDF inviato via e-mail al docente referente il 21/12 (la ricevuta vale come prova della data) | |

### A.2 Raccolta dati (22–28/12/2026)

| ✓ | Voce | Controllo concreto |
|---|---|---|
| ☐ | Consenso firmato prima della sessione | Modulo A firmato, consegnato al docente referente; codice Sxx assegnato in ordine di partecipazione |
| ☐ | Criteri di esclusione chiesti | Nessuna aritmia nota, nessun pacemaker, maggiore età, capace di restare fermo 5 minuti |
| ☐ | Domande pre-sessione | Niente caffeina e niente attività fisica intensa nelle 2 h precedenti, nessun malessere; se una risposta non va bene, si rinvia |
| ☐ | Ambiente standard | Stessa stanza e stessa disposizione della foto; distanza 50–60 cm; pulsossimetro sul dito indice della mano non dominante, senza smalto, con la mano appoggiata sul tavolo all'altezza del cuore |
| ☐ | Sessione completa | Il programma arriva a "MISURA COMPLETATA" (60 s di stabilizzazione + 240 s di misura) |
| ☐ | 9 letture inserite | Il file `riferimento_manuale_Sxx_<sessione>.csv` ha 9 righe; quelle saltate risultano "non inserita" |
| ☐ | Annotazioni sul foglio | Occhiali, barba, trucco, eventuali eventi insoliti, con ora e Sxx |
| ☐ | Backup giornaliero | Copia dei CSV su chiavetta cifrata e sulla cartella OneDrive del progetto; nessun nome reale nei file |
| ☐ | Regola di arresto | Stop a 15 persone analizzabili o alla fine del 28/12; minimo 10 (pre-registrazione B.5) |

### A.3 Analisi e fascicolo (29/12/2026 – 11/01/2027)

| ✓ | Voce |
|---|---|
| ☐ | `validazione` eseguito sui CSV reali; cartella dei risultati archiviata senza modifiche manuali |
| ☐ | Esito di H1 riportato esattamente come scritto in `riepilogo_validazione.txt` (SODDISFATTO / NON DIMOSTRATO / NON SODDISFATTO) |
| ☐ | Tutti i segnaposto [INSERIRE DATO REALE] sostituiti; ogni numero copiato da `riepilogo_validazione.txt` o dalle tabelle CSV e controllato da un secondo autore |
| ☐ | Grafici del comando `demo` (SINTETICI) **non** inclusi nel fascicolo |
| ☐ | RMSSD_PRV e SDNN_PRV presentati solo come esplorativi, mai come HRV validata |
| ☐ | Riferimenti [DA VERIFICARE] controllati sull'articolo originale: marcatura rimossa se confermati, altrimenti eliminati |
| ☐ | Ricerca nel testo: nessuna occorrenza di "Consensus Meter", "accelerometro", "PERCLOS", "AU4", "diagnosi", "rileva emozioni", "macchina della verità" |
| ☐ | Testo ≤ 10 pagine A4; tavole ≤ 10 pagine; abstract inglese ≤ 1 pagina; corpo 11 pt; margini ≥ 2 cm |
| ☐ | Revisione del docente referente (7–8/01) ed eventuale rilettura dell'abstract da parte di un docente di inglese |

### A.4 Adempimenti amministrativi FAST (scadenza 15/01/2027, ore 17:00)

| ✓ | Documento / azione | Note |
|---|---|---|
| ☐ | Bando e scheda 2027 riletti | Da www.fast.mi.it: controllare requisiti, formato e modalità di invio della 39ª edizione [DA VERIFICARE sul bando] |
| ☐ | Scheda di partecipazione compilata e firmata | Firma di ogni autore e del docente referente, se richiesta |
| ☐ | Certificato di iscrizione scolastica per ogni autore | Richiesta in segreteria il **07/01/2027**, giorno del rientro; ritiro entro l'11/01 |
| ☐ | 2 fototessere per ogni autore | Nome e cognome scritti sul retro |
| ☐ | Copia di un documento d'identità per ogni autore | Solo se richiesta dal bando 2027 [DA VERIFICARE sul bando] |
| ☐ | Fascicolo stampato | 10 pagine di testo + 10 di tavole + 1 pagina di abstract inglese; tavole a colori; pagine numerate (12/01) |
| ☐ | Allegati tecnici | `pip_freeze.txt`, `hash_codice.txt`, CSV grezzi pseudonimizzati, solo se ammessi dal bando [DA VERIFICARE sul bando] |
| ☐ | Spedizione cartacea a FAST, Piazzale R. Morandi 2, 20121 Milano | Il **13/01/2027**, con raccomandata o corriere tracciato. Chiedere a FAST se conta la data di spedizione o quella di arrivo: tel. +39 02 77790304, fast@fast.mi.it [DA VERIFICARE] |
| ☐ | Invio e-mail a giovaniescienze@fast.mi.it | PDF del fascicolo e scheda firmata il 13/01; termine ultimo 15/01/2027 ore 17:00. Conservare la ricevuta |
| ☐ | Copia di tutto ciò che è stato inviato | Cartella `CONSEGNA_FAST_2027` con data |

### A.5 In caso di finale (finalisti comunicati entro il 19/02/2027; evento 13–15/03/2027)

| ✓ | Voce |
|---|---|
| ☐ | Poster: problema, metodo, risultati veri, limiti |
| ☐ | Demo dal vivo: SYNAPSE sul portatile con SQI visibile; mostrare anche uno scarto ("MISURA NON ATTENDIBILE") muovendo la testa |
| ☐ | Prove del colloquio: ogni autore sa spiegare tutto il progetto. Domande difficili preparate: perché il pulsossimetro e non l'ECG, perché la PRV è solo esplorativa, la privacy, perché SYNAPSE non è un dispositivo medico |
| ☐ | Video di riserva della demo, solo con un autore che dà il consenso |

## Parte B — Matrice dei rischi

Probabilità (P) e impatto (I): B = bassa, M = media, A = alta.

| # | Rischio | P | I | Contromisura immediata | Segnale d'allarme |
|---|---|---|---|---|---|
| 1 | La webcam integrata ignora esposizione e bilanciamento del bianco manuali | A | M | `--impostazioni-driver` per bloccarli dal driver. Altrimenti luce costante, modalità automatica annotata nel log e nei limiti | Il log riporta "rifiutato" o valori riletti diversi |
| 2 | Molte letture con finestra scartata (SQI basso) | M | A | Più luce frontale diffusa, schienale alto, istruzione a stare fermi. Soglie modificabili **solo** nel pilota | Meno di 6 letture valide su 9 nel pilota |
| 3 | Luce variabile senza luxmetro | M | M | Stanza chiusa, tende chiuse, stessa lampada e stessa posizione, foto della disposizione; la componente `s_luma` dell'SQI scarta i cambi bruschi. Limite dichiarato | Motivo di scarto "luce" frequente |
| 4 | Lettura del pulsossimetro digitata in ritardo o sbagliata | M | M | Avviso sonoro e banner arancione; valore accettato solo entro 20 s; correzione possibile (riga "correzione"); valori fuori 30–220 bpm rifiutati | Colonna `ritardo_s` alta o molte "non inserita" |
| 5 | Il pulsossimetro mostra un valore instabile (dito freddo, movimento) | M | M | Scaldare le mani prima, dito ben inserito, mano appoggiata; annotare sul foglio | Valori che saltano tra letture vicine |
| 6 | Meno di 15 partecipanti | M | M | 3 riserve (S16–S18). Minimo 10 per l'analisi; con N reale si riporta la precisione ricalcolata | Meno di 15 consensi al 21/12 |
| 7 | HR alta (oltre circa 100 bpm) scartata più spesso | M | B | È un comportamento noto dai test sintetici: l'SNR scende e la finestra viene scartata. Si dichiara; la misura è a riposo | Partecipanti agitati o appena arrivati di corsa |
| 8 | Persona con aritmia non dichiarata | B | M | Criterio di esclusione chiesto prima; se emerge dopo, la sessione resta nei dati e il fatto è dichiarato | Letture del pulsossimetro molto irregolari |
| 9 | Perdita di dati (disco, file sovrascritti) | B | A | Nomi file con data e ora della sessione; backup giornaliero su due supporti | — |
| 10 | Violazione della privacy | B | A | Nessun video salvato; solo codici Sxx; tabella dei nomi cartacea dal docente; nessun nome nei file | — |
| 11 | Libreria incompatibile o aggiornata per errore | B | M | `requirements.txt` con versioni fisse; venv dedicato; mai `pip install -U` | `pip check` con errori |
| 12 | Numeri trascritti male nel fascicolo | M | A | Copiare solo dai file prodotti dagli script; controllo incrociato del 30/12 da un secondo autore | — |
| 13 | Certificato di iscrizione non pronto | M | A | Richiesta il 07/01 di mattina; sollecito il 09/01; ritiro entro l'11/01 | Nessuna risposta della segreteria entro il 09/01 |
| 14 | Ritardo nella consegna | M | A | Spedizione e e-mail il 13/01; il 14/01 e il 15/01 sono solo margine | Fascicolo non pronto l'11/01 |
| 15 | Il pilota mostra che la webcam non dà misure utilizzabili | B | A | Attivare il **Piano B** (Parte C) | Al pilota meno di 6 letture valide su 9 anche dopo aver migliorato luce e posizione |

## Parte C — Piano B: validazione offline su UBFC-rPPG

### C.1 Quando si attiva

Il Piano B si attiva in uno di questi casi:
- al go/no-go del 21/12/2026 la webcam integrata non permette misure utilizzabili, anche dopo aver migliorato luce e posizione (rischio 15);
- la raccolta con le persone non è possibile.

In questo caso il fascicolo diventa uno studio di validazione della pipeline su un dataset pubblico. Va dichiarato esplicitamente nel titolo e nel testo.

### C.2 Il dataset

UBFC-rPPG (Bobbia et al. 2019, doi:10.1016/j.patrec.2017.10.017 [DA VERIFICARE]) contiene video del volto con riferimento da pulsossimetro. L'accesso avviene su richiesta agli autori, per uso di ricerca. Prima di usarlo:
1. compilare la richiesta sul sito del dataset;
2. leggere e rispettare la licenza (per esempio: niente immagini dei soggetti nel fascicolo);
3. citare l'articolo.

Formato, frame rate, compressione e durata dei video, e protocollo di registrazione: **da verificare sui file e sulla documentazione ricevuta** [DA VERIFICARE].

### C.3 Struttura delle cartelle

```
SYNAPSE_PianoB/
├── codice/                         (copia dei file v5.0.0, stesso hash SHA-256)
├── dati_ubfc/                      (NON condividere: licenza del dataset)
│   ├── DATASET_2/
│   │   ├── subject1/
│   │   │   ├── vid.avi
│   │   │   └── ground_truth.txt    (3 righe: segnale PPG, HR in bpm, tempo in s)
│   │   └── (una cartella subjectN per ogni soggetto, con gli stessi due file)
│   └── DATASET_1/                  (eventuale: gtdump.xmp, colonne ms e HR)
├── csv_ubfc/                       (uscite di synapse_mvp.py, una per soggetto)
└── risultati_ubfc/                 (uscite di synapse_analisi_statistica.py)
```

### C.4 Come lo gestisce il codice v5.0.0

Non servono modifiche al codice.
- `--video` legge un file al posto della webcam. Il tempo di ogni frame è ricavato dal numero del frame e dal frame rate del file, non dall'orologio. Le righe hanno fase "MISURA"; `t_unix_s` ed `elapsed_s` contengono i secondi dall'inizio del video, non un'ora reale.
- `--gt` legge il riferimento: `ground_truth.txt` (3 righe) oppure `gtdump.xmp` (CSV con millisecondi e HR). Per ogni finestra di 15 s scrive in `hr_ref_bpm` la HR **media** del riferimento negli stessi 15 s del video. Il codice assume che riferimento e video partano insieme da 0.
- Lo script di analisi, quando trova righe con `hr_ref_bpm` già compilato, le usa come coppie dopo averle diradate a finestre di 15 s non sovrapposte, così ogni coppia usa dati diversi.

Test eseguiti su file sintetici:
- lettura dei due formati di riferimento;
- elaborazione di un video sintetico senza volto, che termina correttamente con l'avviso "0 con volto rilevato".

**Non** è stato provato su un video UBFC reale.

### C.5 Comandi (PowerShell, dalla cartella `codice`)

```powershell
# 1. Elaborazione di tutti i soggetti
Get-ChildItem ..\dati_ubfc\DATASET_2 -Directory | ForEach-Object {
    $id = "UBFC_" + ($_.Name -replace 'subject', 's')
    python synapse_mvp.py --video "$($_.FullName)\vid.avi" --gt "$($_.FullName)\ground_truth.txt" `
        --id $id --no-gui --out ..\csv_ubfc
}

# 2. Validazione (stesse metriche dello studio principale)
python synapse_analisi_statistica.py validazione --dati ..\csv_ubfc --out ..\risultati_ubfc --min-letture 3
```

`--min-letture 3` serve perché un video di circa 1 minuto dà solo 3–4 finestre di 15 s non sovrapposte; la durata reale va controllata sui file. Il valore scelto va scritto nella pre-registrazione **prima** di guardare i risultati.

**Prima esecuzione consigliata:** un solo soggetto. Controllare nel CSV che `hr_ref_bpm` sia compilato e plausibile (50–120 bpm) e che `fs_eff` sia vicino al frame rate dichiarato del video.

### C.6 Metriche da riportare

Sono le stesse dello studio principale:
- numero di soggetti e di coppie;
- percentuale di coppie con finestra valida e motivi di scarto;
- MAE con IC 95% bootstrap per soggetto ed esito del criterio H1 (MAE ≤ 5 bpm);
- bias e limiti di accordo al 95% per misure ripetute (Bland e Altman 2007);
- RMSE, MAPE, r di Pearson con IC 95%.

Come analisi secondaria si riporta anche il MAE **senza** filtro SQI (tutte le coppie), per confronto con la letteratura.

### C.7 Limiti da dichiarare nel fascicolo

1. **Non è la nostra webcam né la nostra stanza.** I risultati valgono per la pipeline, non per il portatile della scuola.
2. **Condizioni controllate del laboratorio originale:** il risultato può essere ottimistico rispetto all'uso reale.
3. **Riferimento da pulsossimetro**, non ECG: anche il pulsossimetro ha un errore e un ritardo rispetto al cuore.
4. **Formato del riferimento da verificare** (ordine delle righe, unità, allineamento temporale). Un errore di allineamento produce un errore di HR apparente.
5. **Dataset noto e molto usato.** Non abbiamo regolato i parametri su UBFC: le soglie restano quelle congelate prima.
6. **Niente HRV validata:** la PRV da webcam resta esplorativa.

### C.8 Tempi del Piano B

| Giorno | Attività |
|---|---|
| 21/12/2026 | Decisione al go/no-go e richiesta di accesso al dataset |
| Alla ricezione | Prova su un soggetto, verifica del formato e della durata dei video |
| Giorno successivo | Elaborazione di tutti i soggetti e analisi |
| 06/01/2027 | Integrazione dei risultati nel fascicolo (sezioni 5.2–5.4, tavole 4–8) |

Se l'accesso al dataset non arriva entro il 05/01/2027, il fascicolo presenta il lavoro di ingegneria verificato su segnali sintetici (Tavole 9 e 10) e il protocollo pronto per la raccolta. In quel caso non si fa **alcuna** affermazione sull'accuratezza su persone reali.
