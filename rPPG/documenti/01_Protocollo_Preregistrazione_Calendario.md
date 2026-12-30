# SYNAPSE — Protocollo sperimentale, pre-registrazione e calendario

**Concorso:** FAST "I giovani e le scienze" 2027 (39ª edizione) · **Versione:** 5.0 del 17 dicembre 2026

**Setup reale:** webcam integrata del portatile, Windows 11, Python 3.12.10, pulsossimetro da dito come unico riferimento, nessun luxmetro, 10–15 partecipanti adulti, rientro a scuola il 7 gennaio 2027.

> SYNAPSE è un prototipo di ricerca. Non è un dispositivo medico, non fa diagnosi e non riconosce emozioni, stati mentali o menzogne. Lo studio misura una sola cosa: quanto la frequenza cardiaca (HR) media a riposo stimata da una webcam concorda con quella di un pulsossimetro da dito. RMSSD_PRV e SDNN_PRV calcolati dalla webcam sono indicatori **esplorativi e non validati**: senza un ECG non si può validare la variabilità cardiaca (HRV).

## PARTE A — Protocollo sperimentale

### A.1 Domanda di ricerca

A riposo, in condizioni di luce controllate, quanto concorda la HR media stimata dalla webcam integrata di un portatile (rPPG, algoritmo POS, finestre di 15 s) con la HR letta su un pulsossimetro da dito? Quante letture sono utilizzabili secondo l'indice di qualità del segnale (SQI)?

### A.2 Disegno

- **Studio di accordo tra metodi, within-subject**: ogni partecipante viene misurato **contemporaneamente** dai due strumenti, in una sola sessione a riposo. Ogni persona è il confronto di sé stessa: non ci sono gruppi né condizioni da confrontare.
- **Misure ripetute**: 9 letture per persona (ogni 30 s, da 60 a 300 s), analizzate con metodi per misure ripetute (Bland e Altman 2007) e con intervalli di confidenza che ricampionano le persone, non le singole letture.
- **Campione**: obiettivo 15 adulti analizzabili, minimo 10 (vedi B.5). Si reclutano 18 persone: 15 più 3 riserve.
- **Cecità dell'operatore**: durante la misura il programma **non mostra** la HR della webcam, ma solo "SEGNALE OK" oppure "MISURA NON ATTENDIBILE (motivo)". Chi legge il pulsossimetro non può essere influenzato dal numero della webcam.

### A.3 Misure

| Variabile | Strumento | Ruolo |
|---|---|---|
| Differenza HR webcam − HR pulsossimetro, per ogni lettura con finestra webcam valida | `synapse_mvp.py` + pulsossimetro letto a mano | **Esito primario**: MAE con IC 95% |
| Bias, limiti di accordo al 95% per misure ripetute, RMSE, MAPE, r di Pearson | Come sopra | Secondari (descrittivi) |
| % di letture con finestra webcam valida (SQI ≥ soglia) e motivi di scarto | `synapse_mvp.py` | Secondario |
| Errore nelle letture scartate dall'SQI rispetto a quelle accettate | Come sopra | Esplorativo |
| RMSSD_PRV e SDNN_PRV da webcam | `synapse_mvp.py` | **Esplorativo, non validato** |
| Occhiali, barba, trucco, posizione della luce, ora, modello del pulsossimetro | Scheda di sessione | Descrittive |

Non si raccolgono dati su colore della pelle, origine o salute oltre ai criteri di esclusione. Il colore della pelle influenza la rPPG, ma registrarlo vorrebbe dire raccogliere un dato personale delicato: l'assenza di questo dato è dichiarata come limite.

### A.4 Ambiente e strumenti

- **Stanza**: sempre la stessa, porta chiusa, **tende o tapparelle chiuse**, luce artificiale accesa e costante. Una lampada o un pannello **frontale, diffuso** (con un foglio bianco o un paralume davanti) a circa 1 m dal volto, nessuna finestra o lampada alle spalle del partecipante, nessuno che passa dietro. In assenza di un luxmetro la luce non viene misurata: si controlla tenendo identiche ogni volta le condizioni e si fotografa la disposizione (senza persone) il primo giorno.
- **Webcam**: integrata nel portatile; esposizione e bilanciamento del bianco bloccati dal programma. Se il log riporta che il driver li rifiuta, si usa `--impostazioni-driver` e li si blocca a mano.
- **Pulsossimetro**: [INSERIRE marca e modello], sempre lo stesso, batterie nuove. Sul dito indice della mano non dominante, senza smalto o unghie artificiali, con la mano appoggiata sul tavolo all'altezza del cuore.
- **Portatile**: alimentatore collegato e risparmio energetico disattivato, perché un calo di prestazioni fa perdere frame.

### A.5 Sessione minuto per minuto (circa 15 minuti)

| Tempo | Fase | Cosa si fa |
|---|---|---|
| −10:00 | Accoglienza | Solo alla prima volta: firma del consenso (Modulo A) e assegnazione del codice. Controllo delle regole del giorno (A.6). Telefono del partecipante silenziato e lontano. |
| −07:00 | Posizione | Seduto, schiena appoggiata, volto a 50–60 cm dallo schermo, sguardo verso un punto fisso sopra la webcam. Pulsossimetro applicato, mano appoggiata. |
| −05:00 | Avvio | `python synapse_mvp.py --id S07`. Attendere la finestra; controllare la maschera verde su fronte e guance e la scritta "SEGNALE OK" o il motivo dello scarto. |
| −02:00 | Istruzioni | "Per 5 minuti resta fermo, respira normalmente, non parlare e tieni ferma la mano. Ti dirò io quando abbiamo finito." |
| 00:00 | Tasto `s` | Parte il protocollo automatico. |
| 00:00–01:00 | Stabilizzazione | Nessuna lettura. Il programma calcola già la qualità del segnale. |
| 01:00–05:00 | Misura | A 60, 90, 120, 150, 180, 210, 240, 270 e 300 s compaiono un avviso arancione e un breve suono. L'operatore legge **in quel momento** la HR sul display del pulsossimetro, digita il numero e preme Invio. Scrive lo stesso valore anche sul foglio letture (appendice A.10). Se il display non mostra un valore stabile, non digita nulla: la lettura resta mancante. Un valore sbagliato si corregge digitando quello giusto entro 20 s dall'avviso. |
| 05:00 | Fine | Compare "MISURA COMPLETATA". Tasto `q`. |
| 05:30 | Chiusura | Annotare sulla scheda le covariate e gli eventi (tosse, movimenti, rumori). Controllare che esistano tre file: `synapse_mvp_Sxx_<sessione>.csv`, `riferimento_manuale_Sxx_<sessione>.csv` e `synapse_mvp_Sxx_<sessione>.log`. |

Durante la misura, per qualunque evento (starnuto, colpo di tosse, persona che entra) si preme `m`: il marcatore finisce nel CSV. Una sessione si ripete, in un altro momento, solo per un problema tecnico (programma chiuso, webcam staccata). Il motivo va annotato.

### A.6 Criteri di inclusione ed esclusione

**Inclusione:** maggiorenne (≥ 18 anni); consenso informato firmato (Modulo A).

**Esclusione (dichiarata dal partecipante, senza documentazione medica):** aritmie note; pacemaker o defibrillatore impiantato; impossibilità di restare seduto e fermo per 5 minuti. I minorenni non partecipano a questo studio.

**Regole del giorno** (se non rispettate la sessione si rinvia, la persona non viene esclusa): niente attività fisica intensa nell'ora precedente; nessuna malattia acuta (febbre); niente smalto sul dito del pulsossimetro, oppure uso di un dito senza smalto.

### A.7 Assegnazione dei codici

I codici da S01 a S18 si assegnano in ordine di partecipazione. Non c'è randomizzazione perché c'è una sola condizione. Le riserve (S16–S18) partecipano solo se servono per arrivare a 15 persone analizzabili.

### A.8 Gestione dei dati

- **Pseudonimizzazione**: nei file compare solo il codice. La tabella che collega codici e nomi è **una sola**, cartacea, chiusa a chiave dal docente referente e distrutta entro il 31/03/2027.
- **Nessun video né audio salvato**: i frame sono elaborati nella memoria RAM e scartati; su disco finiscono solo numeri (medie di colore, HR, indici di qualità). Il microfono non viene usato.
- **Nessun dato inviato in rete**: il programma non usa internet né servizi di intelligenza artificiale esterni.
- **Integrità**: i CSV grezzi non si modificano mai. Le analisi lavorano su copie. A fine giornata si fa una copia su una seconda chiavetta. I fogli letture cartacei si conservano insieme ai consensi.

### A.9 Analisi

`python synapse_analisi_statistica.py validazione --dati CARTELLA_DATI --out risultati`

Lo script abbina ogni lettura alla riga della webcam della stessa sessione, entro 1 s. Calcola tutte le metriche della parte B e produce 6 grafici a 300 DPI, 7 tabelle CSV e il file `riepilogo_validazione.txt`. Il comando si esegue **una sola volta** sui dati completi, dopo la fine della raccolta.

### A.10 Foglio letture (da stampare, uno per sessione)

Codice: S____ · Data: ____/____/______ · Ora di inizio: ____:____ · Operatore: ______________

| Lettura | t (s) | HR pulsossimetro (bpm) | Note |
|---|---|---|---|
| 1 | 60 | | |
| 2 | 90 | | |
| 3 | 120 | | |
| 4 | 150 | | |
| 5 | 180 | | |
| 6 | 210 | | |
| 7 | 240 | | |
| 8 | 270 | | |
| 9 | 300 | | |

Covariate: occhiali sì/no · barba sì/no · trucco sì/no · luce come da foto sì/no · eventi: __________________________

## PARTE B — Scheda di pre-registrazione

> Da compilare e congelare **prima** della prima sessione con un partecipante (data prevista: 21 dicembre 2026). Va inviata via e-mail al docente referente, così la data resta certa. Facoltativo: deposito su OSF (osf.io) [DA VERIFICARE: procedura di deposito].

| Voce | Contenuto pre-registrato |
|---|---|
| B.1 Titolo | SYNAPSE: accordo tra la frequenza cardiaca a riposo stimata da una webcam integrata (rPPG POS) e un pulsossimetro da dito, con indice di qualità del segnale. Studio within-subject, 10–15 adulti. |
| B.2 Autori | [Nomi degli studenti] · docente referente [Nome Cognome] |
| B.3 Congelamento | Data [GG/MM/2026]. Impronte SHA-256 di `synapse_mvp.py` e `synapse_analisi_statistica.py`: [incollare l'output di `Get-FileHash *.py -Algorithm SHA256`]. |
| **B.4 H1 (primaria)** | Sulle letture con finestra webcam valida, il MAE tra HR webcam e HR pulsossimetro è ≤ 5 bpm. **Il criterio è dimostrato solo se l'estremo superiore dell'IC 95% del MAE è ≤ 5 bpm.** L'IC si ottiene con bootstrap per soggetto: 5000 ricampionamenti, seme 2027. Con MAE ≤ 5 ma IC oltre 5 bpm l'esito è "non dimostrato (stima imprecisa)"; con MAE > 5 bpm è "non soddisfatto". |
| B.5 Campione e regola di arresto | Si reclutano 18 persone. La raccolta si ferma quando ci sono 15 persone analizzabili, oppure alla fine del 28/12/2026. Il minimo per l'analisi è 10. Se le persone analizzabili sono meno di 10, i risultati vengono presentati come pilota descrittivo, senza giudizio su H1. |
| B.6 Precisione attesa (non potenza) | Calcolo a priori, non dati: se la deviazione standard delle differenze medie per persona fosse 2, 3 o 4 bpm, la semiampiezza dell'IC 95% del bias sarebbe ±1,43 / ±2,15 / ±2,86 bpm con 10 persone e ±1,11 / ±1,66 / ±2,22 bpm con 15 persone (t di Student). |
| B.7 Secondari (descrittivi, senza test di ipotesi) | Bias con IC 95% (bootstrap per soggetto e t sulle medie per persona); limiti di accordo al 95% per misure ripetute (Bland e Altman 2007); RMSE; MAPE; r di Pearson con IC 95%; % di letture con finestra valida; motivi di scarto. Test sul bias sulle medie per persona: Shapiro-Wilk, poi t appaiato oppure Wilcoxon. |
| B.8 Finestra valida | SQI ≥ SQI_THRESHOLD **e** HR tra 42 e 210 bpm **e** nessun buco tra frame > 0,25 s. Le finestre non valide si contano e si riportano, non si sostituiscono. |
| B.9 Letture | Valore letto al momento dell'avviso. Si accettano solo valori tra 30 e 220 bpm digitati entro 20 s dall'avviso. Se lo stesso istante ha due valori, vale l'ultimo (correzione). Il foglio letture cartaceo serve solo per controllare il file; se i due non coincidono, la discrepanza si annota e vale il foglio. |
| B.10 Sessioni | Una sessione è analizzabile con almeno 6 letture abbinate su 9. Per ogni persona si analizza **la prima sessione analizzabile**; le altre si dichiarano escluse. |
| B.11 Dati mancanti e outlier | Nessuna imputazione. Nessuna esclusione di letture o persone per valori estremi. |
| B.12 Soglie SQI (congelate dopo il pilota) | SQI_THRESHOLD = [0,50]; MAX_MOTION_IOD = [0,03]; MAX_LUMA_STD_RATIO = [0,05]; MIN_SNR_DB = [0,0]. Sostituire con i valori finali del pilota del 20/12 e non modificarli più. |
| B.13 Analisi di sensibilità | Stesse metriche su tutte le letture con HR webcam disponibile, senza filtro SQI. |
| B.14 Esplorative (dichiarate tali) | Errore nelle letture scartate dall'SQI rispetto a quelle accettate; RMSSD_PRV e SDNN_PRV da webcam, solo descrittivi e **non validati** (manca l'ECG); relazione tra % di letture valide e covariate. |
| B.15 Deviazioni | Ogni deviazione dal protocollo si annota con data e motivo e si riporta nel fascicolo. |
| B.16 Software | `synapse_mvp.py` e `synapse_analisi_statistica.py` v5.0.0, versioni di `requirements.txt`, `pip freeze` allegato. |

## PARTE C — Calendario operativo (17 dicembre 2026 → 15 gennaio 2027, ore 17:00)

| Data | Giorno | Attività | Prodotto / verifica |
|---|---|---|---|
| 17/12 | gio | Installazione (`pip install -r requirements.txt`, `pip check`), `python test_synapse.py` (23 test), lettura di questo protocollo. Acquisto o verifica di pulsossimetro e batterie. | 23 test superati sul vostro PC |
| 18/12 | ven | Prova della webcam su voi stessi: righe "Webcam:" nel `.log` (esposizione e WB accettati?). Prova dell'inserimento delle letture (cifre, Invio, correzione). Allestimento della stanza e foto della disposizione. | Log webcam; foto della stanza |
| 19/12 | sab | Prova completa tra autori (non inclusa nei dati). Richiesta del consenso a 18 adulti (15 + 3 riserve) e fissazione degli appuntamenti. | Elenco appuntamenti |
| 20/12 | dom | **Pilota** su 2 persone che **non** faranno parte dello studio. Scelta e **congelamento** delle soglie SQI. | Soglie definitive; SHA-256 dei file |
| 21/12 | lun | **Go/no-go.** GO se nel pilota almeno 6 letture su 9 per persona hanno finestra valida e la sessione dura ≤ 15 minuti. Altrimenti si migliorano luce e posizione e si ripete il pilota. Se il problema resta, si passa al Piano B (documento 04). Pre-registrazione inviata via e-mail. | E-mail di pre-registrazione |
| 22/12 | mar | Sessioni S01–S06 (circa 20 minuti l'una, a intervalli di 30 minuti). | 6 sessioni + controllo serale dei file |
| 23/12 | mer | Sessioni S07–S12. | 6 sessioni |
| 24–26/12 | — | Pausa (Vigilia, Natale, Santo Stefano). Controllo di completezza dei file, **senza** guardare i risultati. | Elenco delle sessioni da ripetere |
| 27/12 | dom | Sessioni S13–S15 ed eventuali ripetizioni tecniche. | |
| 28/12 | lun | Riserve S16–S18 se servono per arrivare a 15 persone analizzabili. **Fine della raccolta** (regola B.5). | Dati completi |
| 29/12 | mar | Analisi finale (comando unico, A.9). Archiviazione di CSV grezzi, fogli letture, `pip freeze` e risultati. | 6 grafici + `riepilogo_validazione.txt` |
| 30/12 | mer | Controllo incrociato tra foglio letture e file (B.9). Prima stesura dei risultati. | Tabelle dei risultati |
| 31/12–01/01 | — | Pausa. | |
| 02–05/01 | sab–mar | Stesura del fascicolo: i numeri reali sostituiscono i segnaposto [INSERIRE DATO REALE]. | Bozza completa |
| 06/01 | mer | Epifania: tavole definitive e abstract in inglese. | |
| 07/01 | gio | Rientro a scuola: **richiesta del certificato di iscrizione** in segreteria; revisione del docente referente. | Certificato richiesto |
| 08/01 | ven | Correzioni dopo la revisione; controllo delle pagine (10 + 10 + 1). | |
| 09–10/01 | sab–dom | Rilettura finale; verifica dei riferimenti [DA VERIFICARE]. | |
| 11/01 | lun | Scheda FAST compilata; fototessere; fotocopie dei documenti; ritiro del certificato. | Documenti amministrativi pronti |
| 12/01 | mar | Stampa definitiva e firme; PDF per l'e-mail. | |
| **13/01** | mer | **Spedizione** a FAST, Piazzale R. Morandi 2, 20121 Milano, con servizio tracciabile, e **invio dell'e-mail** a giovaniescienze@fast.mi.it. Chiedere a FAST se conta la data di spedizione o di arrivo [DA VERIFICARE]. | Ricevuta di spedizione; e-mail inviata |
| 14/01 | gio | Margine: verificare la ricezione dell'e-mail; seguire la spedizione. | |
| 15/01 | ven | **Scadenza ore 17:00.** Solo margine di sicurezza. | — |
