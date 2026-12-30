# SYNAPSE: una webcam che misura il battito e dichiara quando non è affidabile

**Autori:** [Nome Cognome, Nome Cognome, Nome Cognome] · classe [—] · [Istituto, città]
**Docente referente:** [Nome Cognome] · **Concorso:** FAST "I giovani e le scienze" 2027
**Area:** ingegneria biomedica, elaborazione di segnali, metodologia della misura

> **Riassunto.** SYNAPSE è un prototipo di ricerca open source che stima la frequenza cardiaca (HR) dalla webcam integrata di un portatile, con la fotopletismografia remota (rPPG, algoritmo POS). Ogni stima è accompagnata da un indice di qualità del segnale (SQI): se la testa si muove, la luce cambia o il segnale è debole, il sistema scrive "misura non attendibile" e ne indica il motivo. Abbiamo confrontato SYNAPSE con un pulsossimetro da dito in [INSERIRE DATO REALE: N] adulti a riposo, con 9 letture ciascuno, in uno studio pre-registrato con operatore in cieco. Risultati: [INSERIRE DATO REALE: MAE con IC 95%, bias, limiti di accordo, % di letture valide]. SYNAPSE non è un dispositivo medico e non riconosce emozioni né stati mentali.

## 1. Il problema

Il battito cardiaco è uno dei segnali fisiologici più semplici da misurare, ma serve comunque un sensore a contatto: un dito nel pulsossimetro, una fascia sul petto, un orologio al polso. La **fotopletismografia remota** (rPPG) promette di misurarlo senza contatto, con la telecamera che ognuno ha già nel portatile. A ogni battito il sangue cambia di pochissimo il colore della pelle del viso, e una telecamera può registrare quel cambiamento.

L'idea è affascinante, ma pone due problemi concreti.

1. **Quanto è accurata una webcam comune?** Gli studi riportano buoni risultati per la HR media a riposo: errori dell'ordine del 2–3% (Woelk et al. 2026) e errori medi assoluti (MAE) sotto 2 bpm su dataset pubblici registrati in laboratorio (Debnath et al. 2026). Sono però risultati ottenuti con telecamere e luci scelte dai ricercatori. La webcam integrata di un portatile scolastico, con le sue regolazioni automatiche, è un caso diverso, e va misurato.
2. **Come capire quando la misura sbaglia?** Una webcam mostra sempre un numero, anche quando la persona si muove o la luce cambia. Un numero sbagliato presentato come giusto è peggio di nessun numero. Un sistema serio deve saper dire "in questo momento non sono affidabile".

**Il nostro contributo** affronta entrambi i problemi: un prototipo completo, trasparente e verificato, che dichiara la propria affidabilità finestra per finestra, misurato contro un pulsossimetro da dito con un protocollo pre-registrato. Diciamo apertamente che cosa è validato (la HR media a riposo) e che cosa resta esplorativo (la variabilità cardiaca da webcam).

## 2. Stato dell'arte

**Come funziona la rPPG.** I metodi classici calcolano, fotogramma per fotogramma, il colore medio di una zona di pelle (fronte, guance) e ne estraggono la componente che oscilla con il cuore. Il metodo **POS** (Plane-Orthogonal-to-Skin; Wang et al. 2017) proietta i colori normalizzati su un piano scelto in modo da attenuare le variazioni di luce e di movimento, che cambiano i tre colori in modo diverso dal sangue. Una misura standard della qualità del segnale è il rapporto segnale/rumore spettrale di de Haan e Jeanne (2013): quanta energia sta attorno alla frequenza del battito e alla sua seconda armonica, rispetto al resto.

**Che cosa conta per l'accuratezza.** La letteratura raccolta per questo progetto indica tre fattori.
- **Luce:** l'errore è minimo con un'illuminazione frontale di 500–700 lux (Tohma et al. 2021), mentre una luce irregolare o troppo forte aumenta gli artefatti (Debnath et al. 2025; Di Lernia et al. 2024).
- **Movimento e parlato:** sono i casi peggiori, secondo la sintesi del report bibliografico allegato (Xu et al. 2026).
- **Telecamera:** scendere da 120 a 30 fotogrammi al secondo e dimezzare la risoluzione non peggiora la stima della HR (Elgendi et al. 2026). Questo è incoraggiante per una webcam comune.

In un confronto diretto, la rPPG ha mostrato una forte convergenza con il pulsossimetro da dito (Di Lernia et al. 2024).

**Media del battito contro variabilità.** Stimare la **HR media** è molto più facile che stimare gli **intervalli tra un battito e l'altro**, da cui si calcola la variabilità cardiaca (HRV, per esempio l'RMSSD). Per l'RMSSD da telecamera gli errori riportati vanno da 8,8 a 25 ms sui dataset pubblici (Xu et al. 2026), e la sintesi della letteratura raccolta per questo progetto conclude che non equivale all'RMSSD misurato con l'ECG. Per questo distinguiamo la **PRV** (variabilità del polso da webcam, esplorativa) dall'HRV vera, che richiede un ECG che noi non abbiamo.

**Il ruolo del pulsossimetro.** Un pulsossimetro da dito misura il polso con la stessa fisica della rPPG (assorbimento della luce da parte del sangue), ma a contatto e con una sorgente di luce propria, quindi con un segnale molto più forte. Non è un ECG: è un riferimento pratico e diffuso, con un proprio errore e una propria media temporale. Per questo il nostro è uno **studio di accordo tra due metodi**, non una misura di "accuratezza assoluta". È il caso per cui sono stati sviluppati i metodi di Bland e Altman (1986; 2007).

## 3. Obiettivi e ipotesi

**Obiettivo.** Misurare quanto la HR media a riposo stimata da SYNAPSE con la webcam integrata di un portatile concorda con la HR di un pulsossimetro da dito, e quante letture sono utilizzabili secondo l'SQI.

**Ipotesi pre-registrata** il [GG/MM/2026], prima della raccolta dei dati:
- **H1:** sulle letture con finestra webcam valida, il MAE è ≤ 5 bpm. Lo consideriamo dimostrato **solo se anche l'estremo superiore dell'intervallo di confidenza al 95% del MAE è ≤ 5 bpm**. Così un risultato "fortunato" su pochi dati non basta.
- **Secondari (descrittivi):** bias, limiti di accordo al 95%, RMSE, MAPE, correlazione, percentuale di letture valide e motivi di scarto.
- **Esplorativi:** l'SQI separa davvero le misure peggiori? E come si comporta la PRV da webcam, che non possiamo validare?

## 4. Materiali e metodi

### 4.1 Il prototipo (Tavole 1 e 2)

SYNAPSE è scritto in Python ed elabora tutto **sul computer**. I passi sono questi.
1. **Acquisizione:** webcam integrata, 1280 × 720 a 30 fps. Esposizione e bilanciamento del bianco vengono **bloccati in manuale**: se restassero automatici, la webcam cambierebbe luminosità da sola e il segnale ne sarebbe disturbato. Il programma registra nel log se il driver accetta l'impostazione; se la rifiuta, si apre la finestra del driver e la si blocca a mano.
2. **Regione di misura:** MediaPipe Face Mesh individua 468 punti del volto. Si usano fronte e guance; la zona della bocca è esclusa.
3. **Segnale di polso:**
   - per ogni fotogramma si calcola il colore medio (R, G, B);
   - i campioni vengono riportati su una griglia uniforme a 30 Hz usando i **tempi reali** dei fotogrammi, perché le webcam ne perdono alcuni e non hanno intervalli regolari;
   - si applica POS su finestre di 1,6 s;
   - un filtro passa-banda 0,7–3,5 Hz (42–210 bpm) toglie le oscillazioni troppo lente o troppo veloci per essere battiti. È un Butterworth in sezioni del secondo ordine, a fase zero.
4. **HR:** picco dello spettro (metodo di Welch) su finestre di 15 s, aggiornato ogni secondo.
5. **Indice di qualità (SQI).** Tre sotto-indici, ciascuno tra 0 e 1:
   - **movimento** della testa, diviso per la distanza tra gli occhi, così non dipende da quanto la persona è vicina alla webcam;
   - **stabilità della luce** sulla pelle;
   - **rapporto segnale/rumore** di de Haan e Jeanne.

   L'SQI è il **minimo** dei tre, quindi basta un solo problema per scartare la finestra. Il programma scrive anche il motivo: "movimento", "luce", "SNR", "buco tra frame".

### 4.2 Il protocollo di misura (Tavola 3)

Abbiamo trasformato il programma in uno strumento di misura che guida l'operatore e riduce gli errori umani.
- **Tempi automatici:** dopo il tasto `s` il programma conta 60 s di stabilizzazione e 240 s di misura.
- **Letture guidate:** ogni 30 s, da 60 a 300 s, compaiono un avviso e un breve suono. L'operatore legge il pulsossimetro, digita il numero e preme Invio. Il valore viene salvato insieme al tempo esatto e al codice della **sessione**, che lo lega senza ambiguità al file della webcam. Valori assurdi (fuori 30–220 bpm) vengono rifiutati. Un errore si corregge digitando di nuovo entro 20 s. Le letture mancanti restano registrate come mancanti, non spariscono. L'operatore scrive anche ogni valore su un foglio di carta, per un controllo incrociato.
- **Operatore in cieco:** il programma **non mostra mai** la HR della webcam, solo "SEGNALE OK" o "MISURA NON ATTENDIBILE (motivo)". Se l'operatore vedesse il numero della webcam, potrebbe essere tentato, anche senza volerlo, di leggere sul pulsossimetro un valore "simile". È un errore sistematico noto nelle misure manuali, e lo abbiamo eliminato alla radice.

### 4.3 Partecipanti e ambiente

Hanno partecipato [INSERIRE DATO REALE: N] adulti volontari ([INSERIRE DATO REALE: età media ± DS; n. con occhiali, barba, trucco]), senza aritmie note né pacemaker. Ogni persona ha fatto **una sessione** di circa 15 minuti, seduta, ferma e in silenzio, con il pulsossimetro sull'indice della mano non dominante appoggiata sul tavolo.

La stanza era sempre la stessa: tende chiuse, una luce frontale diffusa a circa 1 m dal volto, nessuna luce alle spalle. **Non avevamo un luxmetro**, quindi l'illuminazione non è stata misurata. L'abbiamo controllata mantenendo identica la disposizione, documentata con una foto (Tavola 3), e la limitazione è dichiarata nella sezione 6.

### 4.4 Analisi statistica

- **Abbinamento:** ogni lettura del pulsossimetro viene abbinata alla stima della webcam della stessa sessione nello stesso istante (tolleranza 1 s), calcolata sui 15 s precedenti. Le letture distano 30 s, quindi le finestre della webcam non si sovrappongono e nessuna informazione viene contata due volte.
- **Esito primario:** MAE sulle letture con finestra valida. L'intervallo di confidenza al 95% è calcolato con un **bootstrap per soggetto**: 5000 volte si estrae a caso un nuovo campione di persone, ognuna con tutte le sue letture, e si ricalcola il MAE. Si ricampionano le persone e non le singole letture perché le letture della stessa persona si somigliano. Trattarle come indipendenti darebbe un intervallo troppo stretto.
- **Accordo:** bias e limiti di accordo al 95% per misure ripetute (Bland e Altman 2007). Il test sul bias usa le **medie per persona** (Shapiro-Wilk, poi t appaiato o Wilcoxon). La correlazione di Pearson è riportata ma non usata per giudicare: due strumenti possono essere molto correlati e tuttavia in disaccordo (Bland e Altman 1986).
- **Sensibilità ed esplorative:** le stesse metriche su tutte le letture, senza filtro SQI. Errore nelle letture scartate contro quelle accettate. PRV solo descrittiva.
- **Precisione attesa** (calcolo a priori, non dati): con 10–15 persone, se le differenze medie per persona avessero una deviazione standard di 3 bpm, il bias sarebbe stimato entro circa ±1,7–2,2 bpm.

### 4.5 Verifica del software e riproducibilità

Prima di misurare persone abbiamo verificato il codice con **23 test automatici** su segnali generati al computer, di cui conosciamo i valori veri (sezione 5.1). Le soglie dell'SQI sono state scelte su un pilota di 2 persone escluse dallo studio, poi **congelate** e registrate nella pre-registrazione insieme all'impronta digitale SHA-256 dei file del programma. Le versioni delle librerie sono fissate. Un solo comando rigenera tutti i grafici e le tabelle a partire dai file grezzi.

### 4.6 Etica e privacy

- **Consenso:** ogni partecipante ha firmato un consenso informato scritto, con consenso esplicito al trattamento di dati relativi alla salute (art. 9 GDPR).
- **Pseudonimizzazione:** nei file compaiono solo codici (da S01 a S18). La tabella che collega codici e nomi è su carta, custodita dal docente e distrutta entro il 31/03/2027. Del pulsossimetro abbiamo registrato solo la HR, non la saturazione di ossigeno. Non abbiamo raccolto il colore della pelle (vedi limiti).
- **Video e audio:** le immagini della webcam sono elaborate **solo nella memoria temporanea (RAM)** e non vengono mai salvate. Il microfono non è usato. **Nessun dato ha lasciato il computer.**
- **Se si aggiungesse un modello linguistico in cloud.** Una versione futura potrebbe includere un assistente conversazionale basato su un modello linguistico (LLM) raggiunto via internet tramite API. In quel caso **il testo della conversazione uscirebbe dal dispositivo** e verrebbe elaborato dal fornitore del servizio, mentre video e audio grezzi resterebbero nella RAM locale senza essere salvati. Servirebbero un'informativa specifica, la riduzione al minimo del testo inviato e la valutazione del fornitore. L'elaborazione locale riduce i rischi, ma da sola non basta a garantire la conformità alle norme.

## 5. Risultati

### 5.1 Verifica del software su segnali sintetici (Tavole 9 e 10)

Abbiamo generato al computer segnali di polso con valori veri noti, aggiungendo frame persi, piccole variazioni di luce e rumore.
- **HR su finestre pulite:** a 72,3 bpm la stima è stata 72,5 bpm. A 49,6, 64,9, 79,9 e 96,6 bpm veri le stime sono state 49,8, 65,3, 80,9 e 97,6 bpm (errori da 0,2 a 1,0 bpm).
- **Comportamento dell'SQI:**
  - un movimento della testa, una luce instabile al ±15%, un segnale fatto di solo rumore e mezzo secondo senza volto hanno prodotto **ciascuno** una finestra scartata, con il motivo corretto;
  - aumentando il rumore del sensore (0,06% → 0,15% → 0,30%), l'SNR è sceso da +6,2 a −7,0 dB e le finestre sono passate da valide a scartate, mentre l'errore sulla HR saliva da 0,5 a 2,3 bpm.
- **Un limite emerso dai test:** a frequenze alte il segnale sintetico perde qualità. A 109 bpm la stima era ancora corretta (108,6), ma l'SNR scendeva sotto 0 dB e la finestra veniva scartata. A 120 bpm la stima era sbagliata (65 bpm) e l'SQI l'ha **rifiutata**. A riposo la HR degli adulti è quasi sempre più bassa, ma questo comportamento va tenuto presente.
- **PRV (Tavola 10):** senza rumore la pipeline ricostruisce l'RMSSD (38 ms contro 44 ms veri). Con un rumore dello 0,02% e dello 0,06%, che lascia la HR corretta, l'RMSSD stimato sale a 63 e a 127 ms. È la ragione numerica per cui consideriamo la PRV da webcam solo esplorativa.
- **Controllo della procedura:** su un dataset sintetico di 12 persone con casi difficili inseriti apposta (una sessione interrotta, una lettura mancante, una lettura corretta) l'analisi ha:
  - escluso la sessione interrotta;
  - contato la lettura mancante;
  - tenuto il valore corretto;
  - ricostruito il bias inserito (+0,8 bpm) come +0,68 bpm [IC 95% +0,35; +1,00].

### 5.2 Partecipanti e letture (Tavola 4)

[INSERIRE DATO REALE: persone reclutate, analizzate ed eventuali sessioni escluse con il motivo; letture previste, inserite, abbinate e con finestra valida.]

### 5.3 Accordo tra webcam e pulsossimetro (Tavole 5 e 6)

[INSERIRE DATO REALE: Tabella 1 — MAE [IC 95% bootstrap], RMSE, MAPE, bias [IC 95%], limiti di accordo al 95% per misure ripetute, r [IC 95%], numero di letture e di persone.]

[INSERIRE DATO REALE: commento della Tavola 5 (Bland-Altman): il disaccordo cambia con il livello di HR? Della Tavola 6: ci sono persone con errore sistematicamente più alto, e con quali covariate (occhiali, barba, trucco)?]

**H1 (MAE ≤ 5 bpm):** [INSERIRE DATO REALE: soddisfatto / non dimostrato / non soddisfatto, con il valore dell'estremo superiore dell'IC].

### 5.4 Qualità del segnale (Tavole 7 e 8)

[INSERIRE DATO REALE: % di letture con finestra valida per persona; motivi di scarto più frequenti; MAE senza filtro SQI; MAE delle sole letture scartate rispetto a quelle accettate.]

## 6. Discussione

**Che cosa possiamo dire.** [INSERIRE DATO REALE: frase di sintesi su H1 e sul bias.] Se il criterio è soddisfatto, il risultato è coerente con quanto riportato per la HR media a riposo (Woelk et al. 2026; Debnath et al. 2026). La novità è averlo misurato con la webcam integrata di un portatile scolastico, con un protocollo che rende la misura ripetibile e controllabile. Il confronto tra letture accettate e scartate dice se l'SQI fa davvero il suo lavoro. [INSERIRE DATO REALE: frase sul confronto.]

**Limiti, dichiarati apertamente.**
1. **Riferimento non perfetto.** Il pulsossimetro non è un ECG: ha un proprio errore e calcola la HR su una propria finestra temporale (pochi secondi), diversa dai 15 s della webcam. Una parte del disaccordo misurato è dovuta al pulsossimetro e alla normale variazione del battito con il respiro. Inoltre la lettura è fatta a occhio, a un istante preciso.
2. **Luce non misurata.** Senza luxmetro non sappiamo se eravamo nella fascia ottimale di 500–700 lux. Le condizioni sono state tenute costanti e documentate, ma non quantificate.
3. **Campione piccolo e omogeneo.** [INSERIRE DATO REALE: N] adulti volontari, una sola stanza, una sola webcam. Non abbiamo registrato il colore della pelle, che influenza la rPPG. Per questo i risultati non si possono generalizzare a tutte le persone.
4. **Solo riposo.** Persone ferme, in silenzio, con luce costante. Con movimento, parlato o luce variabile la quota di misure scartate crescerebbe. L'SQI rende questo limite **visibile** invece di nasconderlo.
5. **HR alte.** I test sintetici mostrano una perdita di qualità sopra circa 100 bpm. A riposo è raro, ma non va escluso.
6. **Niente HRV validata.** Senza un ECG, RMSSD_PRV e SDNN_PRV da webcam restano esplorativi.

## 7. Creatività e prospettive

1. **Una macchina che sa dire "non lo so".** L'SQI basato sul minimo dei sotto-indici trasforma la webcam da strumento che mostra sempre un numero a strumento che dice quando fidarsi e perché. Ogni scarto ha un motivo leggibile (movimento, luce, segnale), utile anche a chi usa il sistema per correggersi.
2. **Il protocollo dentro il programma.** Tempi automatici, letture guidate con avviso, valori collegati alla sessione, correzioni tracciate, letture mancanti contate, operatore in cieco. Sono scelte che di solito restano sulla carta. Le abbiamo scritte nel codice e verificate con test automatici.
3. **Dimostrare i limiti, non solo i successi.** Con segnali sintetici abbiamo mostrato *dove* la pipeline smette di funzionare (rumore, HR alte, variabilità cardiaca) e che in quei casi l'SQI la ferma.
4. **Privacy fin dalla progettazione.** Nessuna immagine salvata, tutto in locale, solo codici nei file, nessun dato non necessario (né saturazione né colore della pelle). Per un eventuale assistente in cloud, il progetto indica in anticipo che cosa uscirebbe dal dispositivo.
5. **Sviluppi.**
   - Ripetere la validazione con un ECG o una fascia toracica, per misurare anche la variabilità cardiaca.
   - Allargare il campione e includere persone con diverse tonalità di pelle, con il loro consenso specifico.
   - Validare offline la pipeline su dataset pubblici (UBFC-rPPG).
   - Usare la misura validata in uno studio sulla respirazione lenta guidata, che la letteratura associa a un aumento acuto della variabilità cardiaca (Shao et al. 2024; Laborde et al. 2022).

## 8. Conclusioni

Abbiamo costruito, verificato e messo alla prova un sistema aperto che misura il battito con la webcam di un portatile e **dichiara quando la misura non è attendibile**. Lo abbiamo confrontato con un pulsossimetro da dito in uno studio pre-registrato con operatore in cieco. [INSERIRE DATO REALE: conclusione in una frase.] Il risultato più utile, per chi progetta strumenti di misura a basso costo, è il metodo: misurare l'accordo onestamente, con i propri limiti in vista e con un software che chiunque può rieseguire.

## Bibliografia

Legenda:
- **[ALLEGATI]:** riferimento con DOI presente nella bibliografia del dossier allegato al progetto.
- **[REPORT]:** studio citato nel report bibliografico allegato senza DOI.
- **[DA VERIFICARE]:** letteratura non presente negli allegati. Il DOI risolveva su doi.org il 16/12/2026, ma l'articolo va letto prima della consegna.

- Bland JM, Altman DG (1986). Statistical methods for assessing agreement between two methods of clinical measurement. *Lancet*. doi:10.1016/S0140-6736(86)90837-8 [DA VERIFICARE]
- Bland JM, Altman DG (2007). Agreement between methods of measurement with multiple observations per individual. *J Biopharm Stat*. doi:10.1080/10543400701329422 [DA VERIFICARE]
- Bobbia S et al. (2019). Unsupervised skin tissue segmentation for remote photoplethysmography. *Pattern Recognit Lett*. doi:10.1016/j.patrec.2017.10.017 [DA VERIFICARE]
- Debnath et al. (2025); Debnath et al. (2026). [REPORT — DOI da recuperare] [DA VERIFICARE]
- de Haan G, Jeanne V (2013). Robust pulse rate from chrominance-based rPPG. *IEEE Trans Biomed Eng*. doi:10.1109/TBME.2013.2266196 [DA VERIFICARE]
- Di Lernia et al. (2024). [REPORT — DOI da recuperare] [DA VERIFICARE]
- Elgendi et al. (2026). [REPORT — DOI da recuperare] [DA VERIFICARE]
- Laborde S et al. (2022). Effects of voluntary slow breathing on heart rate and heart rate variability: a systematic review and a meta-analysis. *Neurosci Biobehav Rev*. doi:10.1016/j.neubiorev.2022.104711 [DA VERIFICARE]
- Shao et al. (2024). [REPORT — DOI da recuperare] [DA VERIFICARE]
- Tohma et al. (2021). [REPORT — DOI da recuperare] [DA VERIFICARE]
- Wang W, den Brinker AC, Stuijk S, de Haan G (2017). Algorithmic principles of remote PPG. *IEEE Trans Biomed Eng*. doi:10.1109/TBME.2016.2609282 [DA VERIFICARE]
- Woelk SP et al. (2026). *Behav Res Methods*. doi:10.3758/s13428-026-02953-x [REPORT; DA VERIFICARE]
- Xu et al. (2026). [REPORT — DOI da recuperare] [DA VERIFICARE]

<<<PAGEBREAK>>>

# Tavole (pagine di figure, schemi e tabelle: massimo 10)

Ogni tavola occupa una pagina A4 separata dal testo, nel rispetto del limite di 10 pagine di testo più 10 di tavole. Le tavole 5–8 si generano con `synapse_analisi_statistica.py validazione` dai CSV reali. Le tavole 9–10 riportano i test sintetici di `rapporto_test_output.txt`. **Non usare** i grafici del comando `demo`, che sono sintetici e marcati come tali.

| N. | Titolo | Contenuto e struttura | Didascalia da stampare |
|---|---|---|---|
| 1 | Architettura di SYNAPSE | Schema a blocchi: webcam → volto e ROI (MediaPipe) → colore medio → ricampionamento → POS → filtro → spettro → HR + SQI → CSV. Freccia tratteggiata "nessun dato fuori dal PC". Riquadro a parte: pulsossimetro → lettura digitata → CSV di riferimento, con lo stesso codice di sessione. | "Architettura di SYNAPSE. Tutta l'elaborazione avviene sul portatile; su disco restano solo numeri associati a un codice." |
| 2 | Dalla pelle al battito | Esempio su un autore che ha dato il consenso, oppure su segnale sintetico dichiarato: maschera ROI (senza volto riconoscibile), tracce R, G, B, segnale POS, segnale filtrato, spettro con f₀ e 2f₀ e le bande del calcolo dell'SNR. | "Elaborazione di una finestra di 15 s: colore medio della pelle → POS → filtro 0,7–3,5 Hz → spettro di Welch. Le bande grigie sono il modello di de Haan e Jeanne per l'SNR." |
| 3 | Setup e protocollo | Foto della stanza senza persone (luce frontale, distanza, posizione del pulsossimetro). Sotto: linea del tempo 0–60 s di stabilizzazione e 60–300 s di misura, con le 9 letture. A lato: schermata del programma con "SEGNALE OK" e avviso di lettura, senza volto. | "Setup e protocollo. L'operatore legge il pulsossimetro all'avviso e non vede mai la HR della webcam." |
| 4 | Partecipanti e letture | Diagramma di flusso: persone reclutate → sessioni → sessioni analizzate (prima sessione con ≥ 6 letture) → letture previste → inserite → abbinate → con finestra valida. Motivi di esclusione. | "Flusso dei partecipanti e delle letture. [INSERIRE DATO REALE: numeri]." |
| 5 | Bland-Altman | `01_bland_altman_hr.png` | "Accordo tra HR webcam e HR del pulsossimetro. Linea continua: bias; linee tratteggiate: limiti di accordo al 95% per misure ripetute (Bland e Altman 2007)." |
| 6 | Scatter ed errore per persona | `02_scatter_hr.png` + `03_errore_per_soggetto.png` | "Sinistra: HR webcam contro HR del pulsossimetro, con retta di identità. Destra: errore assoluto per partecipante; linea tratteggiata a 5 bpm." |
| 7 | Letture valide e motivi di scarto | `04_letture_valide_per_soggetto.png` + `05_motivi_di_scarto.png` | "Letture con finestra webcam valida per partecipante (valide/abbinate) e motivi di scarto durante la misura." |
| 8 | L'SQI separa le misure peggiori? | `06_errore_valide_vs_scartate.png` + riquadro con MAE con e senza filtro SQI | "Errore assoluto nelle letture accettate e scartate dall'SQI (analisi esplorativa)." |
| 9 | Verifica del software | Tabella dai test sintetici: HR vera contro stimata a 50–120 bpm con SNR e esito; rumore 0,06–0,30% con SNR, errore ed esito; casi di scarto (movimento, luce, solo rumore, buco). | "Verifica su segnali SINTETICI con valore vero noto. Ogni finestra accettata ha errore < 1,5 bpm; quando la qualità crolla, l'SQI la scarta." |
| 10 | Perché la PRV da webcam è esplorativa | Grafico a barre: RMSSD vero 43,5 ms contro stimato a rumore 0%, 0,02%, 0,06% (38,2; 62,9; 127,1 ms). Esempio del battito mancato: regola sicura 45,9 ms contro 227,7 ms senza pulizia. | "Su segnali SINTETICI piccoli errori nella posizione dei picchi gonfiano l'RMSSD da webcam anche quando la HR resta corretta." |

<<<PAGEBREAK>>>

# Abstract (English)

**SYNAPSE: a laptop webcam that measures heart rate and states when it is not reliable**

[Authors] · [School, city, Italy] · FAST "I giovani e le scienze" 2027

**Background.** Remote photoplethysmography (rPPG) estimates heart rate (HR) from subtle colour changes of facial skin recorded by an ordinary camera. Published work reports good agreement for resting mean HR under laboratory conditions. Built-in laptop webcams, however, are rarely evaluated, and most systems display a number even when the signal is unusable. We aimed to measure the agreement between a built-in webcam and a finger pulse oximeter at rest, with a system that flags unreliable estimates.

**Methods.** We developed SYNAPSE, an open-source Python prototype that runs entirely on the laptop and saves no images. It tracks 468 facial landmarks (MediaPipe) and averages the colour of the forehead and cheeks. The traces are resampled onto a uniform 30 Hz grid using real frame timestamps, the pulse is extracted with the Plane-Orthogonal-to-Skin (POS) algorithm and a zero-phase 0.7–3.5 Hz Butterworth filter is applied. HR is then estimated from the Welch spectrum over 15-s windows. A signal quality index (SQI) rejects unreliable windows and reports the reason. It is defined as the minimum of three sub-indices: head motion normalised by inter-ocular distance, luminance stability and spectral signal-to-noise ratio. The measurement protocol is built into the software: 60 s of stabilisation, then nine prompted oximeter readings every 30 s, typed in and linked to the webcam record by a session code. The operator never sees the webcam HR. [INSERT REAL DATA: N] adults were measured once at rest in a room with constant, diffuse frontal lighting; no lux meter was available. The pre-registered criterion was a mean absolute error (MAE) ≤ 5 bpm, considered met only if the upper bound of the subject-level bootstrap 95% confidence interval was ≤ 5 bpm. Agreement was summarised with Bland–Altman limits for repeated measures.

**Results.** [INSERT REAL DATA: number of readings and percentage with a valid window; MAE with 95% CI; bias and 95% limits of agreement; MAE of rejected versus accepted readings.] In software verification with synthetic signals of known ground truth, every accepted window had an HR error below 1.5 bpm. Windows corrupted by motion, unstable light, noise or missing frames were rejected with the correct reason. Sensor noise of only 0.02–0.06% inflated webcam-derived RMSSD from 43.5 ms to 63–127 ms while HR remained accurate. We therefore treat webcam pulse-rate variability as exploratory.

**Conclusions.** [INSERT REAL DATA: one-sentence conclusion.] The reference was a finger oximeter rather than an ECG, lighting was controlled but not measured, and the sample was small. SYNAPSE is a research prototype, not a medical device. It does not diagnose and does not recognise emotions or mental states. Its main contribution is a transparent, reproducible measurement procedure in which the instrument states when it should not be trusted.
