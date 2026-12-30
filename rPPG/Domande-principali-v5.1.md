# Domande principali · SYNAPSE v5.1

*Appunti di lavoro per la valutazione personale.*

La **v5.1** è la seconda revisione da quando ho preso in mano il progetto. Per verificare cosa fa il programma uso il [codice disponibile al commit `62b6544`](https://github.com/Lorenzo-Lanzo/rPPG-Project/tree/62b6544720a7eeb25e6d050716b183a2ffbe3003/rPPG/codice), che si identifica come **5.0.0**. Le osservazioni sull’implementazione valgono per quei file.

Seguo l’ordine di [Primi pensieri e risposte](Primi%20pensieri%20e%20risposte.docx), dove sono raccolte le valutazioni, e riprendo in fondo le [domande per l’ingegnere](Domande%20per%20ingegnere.docx). I riquadri riassumono gli appunti di partenza, con brevi citazioni fra virgolette. Sotto ciascuno c’è il commento critico.

[1. Pipeline](#1-pipeline-per-la-stima-di-hr) · [2. SQI](#2-sqi--signal-quality-index) · [3. Studio](#3-struttura-dello-studio) · [4. ML](#4-valore-aggiuntivo-del-ml) · [Miglioramenti](#miglioramenti-ml) · [Sei domande finali](#domande-per-lingegnere)

## Cosa mi viene chiesto

### 1. Pipeline per la stima di HR

> **Appunto.** Cercare in letteratura se la sequenza di elaborazione è difendibile e se qualcuno ha già confrontato POS, CHROM e canale verde.

**Terrei POS per stimare la frequenza del polso a riposo**, indicata come HR nel progetto. La domanda primaria (H1) è se, sulle letture accettate, l’errore medio assoluto (MAE) rispetto al pulsossimetro resti entro 5 battiti al minuto (bpm), incluso il limite superiore dell’intervallo di confidenza al 95%.

Il passaggio che descriverei con maggiore precisione è quello dal segnale al numero in bpm. La letteratura sostiene la scelta del metodo. La durata effettiva della stima e la capacità di riconoscere un picco sbagliato dipendono da come SYNAPSE elabora le finestre.

#### Dal volto al colore. Che cosa succede se una sola guancia è illuminata male?

[Kwon et al., 2015](https://doi.org/10.1109/EMBC.2015.7319499) indicano fronte e guance come zone favorevoli per la misura. [Boccignone et al., 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9044207/) descrivono come individuare le regioni del volto con MediaPipe e analizzarle anche separatamente.

In SYNAPSE, Face Mesh individua le tre zone e il programma [ne riunisce i pixel in un’unica maschera](codice/synapse_mvp.py#L462-L474). Per ogni fotogramma calcola tre numeri, le medie di rosso, verde e blu. Ogni pixel ha lo stesso peso. Se la fronte occupa metà della maschera, contribuisce per metà a ciascuna media.

**Implicazione.** Immagino di ruotare appena la testa. La maschera può continuare a seguire bene il volto mentre un riflesso si sposta su una guancia. Nella media RGB entra ora una variazione di colore dovuta al riflesso. Se si ripete a ritmo regolare, può competere con la pulsazione e spostare la HR stimata. Dalla sola media complessiva non riesco più a capire quale zona abbia introdotto il disturbo.

**Come lo verificherei.** In una prova dedicata calcolerei contemporaneamente le tracce di fronte, guancia destra, guancia sinistra e maschera completa. Se il picco della maschera completa segue solo quello della guancia illuminata, mentre le altre due regioni concordano con il riferimento, avrei un motivo concreto per rivedere la scelta della maschera. Per questa verifica servono i dati durante l’acquisizione. Il [CSV attuale](codice/synapse_mvp.py#L757-L773) conserva le stime e gli indici di qualità, senza le tracce RGB.

#### Dal colore al segnale pulsatile. Che cosa può recuperare POS?

I fotogrammi possono arrivare a intervalli irregolari. [SYNAPSE usa i tempi registrati](codice/synapse_mvp.py#L152-L168) per ricostruire una griglia a 30 Hz, con un campione ogni 33,3 ms. Fra due osservazioni interpola lungo una retta. Se per 0,20 s mancano dati, collega i due estremi. Un eventuale massimo del segnale in mezzo a quel tratto va perso.

Sulla griglia regolare opera [POS, descritto da Wang et al., 2017](https://doi.org/10.1109/TBME.2016.2609282). In ogni blocco di 1,6 s l’algoritmo divide ciascun canale per la propria media locale, poi combina le differenze di colore `G − B` e `G + B − 2R`. Se i tre canali normalizzati aumentano della stessa quantità, il contributo comune si cancella in entrambe le differenze. Una variazione che interessa soprattutto il verde può invece sopravvivere, sia che dipenda dal polso sia che dipenda dalla luce.

**Implicazione.** Una griglia finale a 30 Hz può contenere molti valori interpolati. Inoltre, un intervallo di 0,20 s tra due frame validi è ammesso dal [controllo sui buchi fra frame](codice/synapse_mvp.py#L382-L413), che esclude la finestra oltre 0,25 s. Se questi intervalli si ripetono, la forma del segnale può cambiare abbastanza da indebolire il picco del polso.

**Come lo verificherei.** Sulle letture abbinate confronterei errore e frequenza degli scarti al variare di `fs_eff` (frequenza effettiva dei frame con volto) e `max_gap_s` (intervallo massimo fra questi frame). Per isolare l’effetto dell’interpolazione, ripeterei poi la stima su uno stesso segnale sintetico prima completo e poi con brevi sequenze di campioni mancanti.

#### Dal segnale alla HR. Quando il picco più alto può ingannare?

[pyVHR, figure 6–7](https://doi.org/10.7717/peerj-cs.929) mostra come risalire dal segnale pulsatile alla frequenza del massimo spettrale. In SYNAPSE il [filtro Butterworth](codice/synapse_mvp.py#L200-L241) attenua le oscillazioni fuori da 0,7–3,5 Hz. Il programma cerca nella stessa banda la frequenza con più potenza e la moltiplica per 60 per ottenere i bpm.

**Implicazione.** Un polso di 72 bpm corrisponde a 1,2 Hz. Se il profilo dell’onda produce anche una componente a frequenza doppia, 2,4 Hz, entrambe passano il filtro. Se prevale la seconda, la stima diventa 144 bpm. Anche 144 è nell’intervallo ammesso. L’interpolazione parabolica precisa la posizione del picco scelto. La FFT a 4096 punti rende più fitta la griglia delle frequenze. Nessuna delle due operazioni verifica che il picco scelto corrisponda al battito.

**Come lo verificherei.** Cercherei le coppie in cui la HR della webcam è circa il doppio o la metà di quella del pulsossimetro. È un indizio da verificare osservando lo spettro e i due picchi in una prova dedicata. Per un disturbo periodico che cade a una frequenza diversa da un’armonica, il [punto 2](#un-caso-in-cui-la-distinzione-cambia-il-verdetto) contiene un esempio riproducibile.

#### Quanto tempo rappresenta una lettura?

**SYNAPSE ricalcola la HR circa una volta al secondo sugli ultimi 15 s disponibili. A ogni ricalcolo, Welch usa direttamente i primi 12 s del segnale filtrato.** La parte che scorre di un campione alla volta è POS.

| Operazione | Dati utilizzati | Quando avanza |
| --- | --- | --- |
| [Acquisizione](codice/synapse_mvp.py#L901-L921) | Una terna RGB con il tempo di acquisizione | A ogni fotogramma con volto e maschera utilizzabili. |
| [Aggiornamento della HR](codice/synapse_mvp.py#L738-L752) | I frame disponibili negli ultimi 15 s | Al primo frame elaborato dopo che è trascorso almeno 1 s dal calcolo precedente. Fra due aggiornamenti resta l’ultima stima. |
| [POS](codice/synapse_mvp.py#L171-L197) | 48 campioni per volta, pari a 1,6 s | Dentro ogni ricalcolo usa i campioni 1–48, poi 2–49, poi 3–50 e così via. Somma i contributi sovrapposti per ricostruire un’unica traccia, come in [rPPG-Toolbox](https://github.com/ubicomplab/rPPG-Toolbox/blob/8fe3978b0bc9aef55aa23fae6a2fed84062e0ae8/unsupervised_methods/methods/POS_WANG.py). |
| [Welch](codice/synapse_mvp.py#L216-L241) | Un segmento completo di 360 campioni, pari a 12 s | Riparte dall’inizio della traccia filtrata a ogni aggiornamento della HR. Dentro quei 15 s non c’è spazio per un secondo segmento completo con il passo scelto. |

**Perché proprio 12 s?** Nel codice [la durata della raccolta per ciascuna stima](codice/synapse_mvp.py#L90-L99) e [la lunghezza del segmento di Welch](codice/synapse_mvp.py#L221-L227) sono impostate separatamente. La prima vale 15 s. La seconda è fissata esplicitamente a `12 × 30 = 360` campioni. Il codice non documenta il motivo di questa scelta.

Normalmente [Welch](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.welch.html) calcola uno spettro per ciascun segmento completo e poi ne fa la media. Con il 50% di sovrapposizione il secondo segmento comincia 6 s dopo il primo.

```text
Secondi dall’inizio del blocco
0           6           12    15    18
|-----------|-----------|-----|     |
[========== 15 s =============]       dati disponibili
[======== 12 s =========]             primo segmento usato
            [======== 12 s =========] secondo segmento incompleto
```

Per averne due servirebbero 18 s, cioè 540 campioni. In 15 s ne ho circa 450. Rimane quindi **un solo spettro**, senza il beneficio della media fra segmenti. I 6 s indicano il passo interno che Welch userebbe se ci fosse spazio. La webcam aggiorna la stima circa ogni secondo. I 30 s tra due avvisi del pulsossimetro stabiliscono soltanto quali istanti si usano per il confronto manuale.

**Che cosa cambia alla lettura successiva?** Con frame regolari e aggiornamenti esattamente al secondo si ottiene questa sequenza. Gli estremi sono arrotondati.

| Istante della stima | Blocco elaborato | Tratto filtrato usato direttamente da Welch | Centro del segmento |
| --- | --- | --- | --- |
| 60 s | 45–60 s | 45–57 s | 51 s |
| 61 s | 46–61 s | 46–58 s | 52 s |
| 62 s | 47–62 s | 47–59 s | 53 s |

Due stime consecutive condividono circa 11 dei 12 s di osservazione spettrale (circa il 92%). È quindi normale che si somiglino. La finestra di Hann dà più peso al centro che agli estremi. A 60 s pesano soprattutto i dati intorno a 51 s. Questo non implica un ritardo fisso di 9 s da correggere sul pulsossimetro. Il picco dipende da come il ritmo varia nel segmento e da quanto sono forti le diverse oscillazioni.

**E gli ultimi 3 s?** Contribuiscono a POS, al filtraggio avanti e indietro e al [calcolo dell’SNR sull’intera traccia POS](codice/synapse_mvp.py#L388-L400). Possono quindi influenzare indirettamente la HR e cambiare il giudizio di qualità, pur restando fuori dal segmento su cui si cerca il picco. Se mancano frame agli estremi, il blocco effettivo può essere più corto dei 15 s nominali e anche la coda si accorcia.

**Una prova sul codice.** Ho simulato un polso che passa bruscamente da 72 a 96 bpm a 57 s. A 60 s il programma stima ancora 72,0 bpm. A 64 s stima 72,6 bpm e scarta la finestra per SNR insufficiente. A 67 s accetta 94,9 bpm. L’esempio mostra come possano cambiare in tempi diversi la stima e la decisione di accettarla. I tempi osservati dipendono dal segnale simulato.

<details>
<summary>Riprodurre il cambio di frequenza dalla cartella codice</summary>

```python
import numpy as np
import synapse_mvp as sm

for fine in (60, 64, 67):
    t = np.arange((fine - 15) * 30, fine * 30 + 1) / 30
    fase = 1.2 * t + 0.4 * np.maximum(t - 57, 0)
    polso = np.sin(2 * np.pi * fase)[:, None]
    rgb = np.array([150, 110, 90]) * (1 + 0.004 * polso * [0.33, 0.77, 0.53])
    r = sm.analyze_hr_window(t, rgb, np.zeros(len(t) - 1))
    print(fine, round(r["hr_bpm"], 1), r["valid"], r["motivo"])
```

</details>

**Che cosa farei rispetto ai 15 s previsti?** Se voglio stimare la frequenza dominante usando tutta la traccia disponibile, proverei un unico segmento lungo quanto la traccia filtrata (`nperseg=len(x)`). Se voglio anche mediare più spettri con Welch, in 15 s entrano due segmenti da 10 s sovrapposti al 50% (0–10 e 5–15 s). In cambio, ogni segmento più corto distingue meno bene frequenze vicine. Se il metodo per H1 è già congelato, lo manterrei e descriverei la stima come **frequenza dominante sui primi 12 s del segnale filtrato in un blocco nominale di 15 s, aggiornato circa una volta al secondo**. Valuterei le varianti separatamente, sugli stessi segnali.

---

**Il confronto con CHROM e verde esiste.** [Liu et al., rPPG-Toolbox, tabella 2 e §3.4](https://arxiv.org/pdf/2210.00716v3) riportano questi MAE in bpm calcolati a livello di video. Nella colonna PhysNet il modello è stato addestrato su PURE.

| Dataset di prova | GREEN | CHROM | POS | PhysNet |
| --- | ---: | ---: | ---: | ---: |
| UBFC-rPPG | 19,81 | 3,98 | 4,00 | 0,98 |
| MMPD | 21,68 | 13,66 | 12,36 | 13,93 |

Su UBFC-rPPG i valori di CHROM e POS distano 0,02 bpm. Su MMPD il valore di POS è più basso e anche il vantaggio della rete cambia segno. È una buona ragione scegliere POS anche senza ripetere l’intero confronto. Quelle stime per video non predicono l’esito di H1 sulle nostre finestre selezionate.

### 2. SQI — Signal Quality Index

> **Appunto.** Basta che fallisca un solo criterio perché il minimo scenda sotto 0,50. «Mi sembra una forzatura cercare di combinare i vari parametri in questo modo». Quanto significato fisico rimane dopo le trasformazioni, specie per l’SNR? Sopra soglia l’indice mi dice ancora qualcosa?

#### Ha senso discuterne se è già stato scelto?

**Sì, perché l’SQI decide su quali letture si valuta H1.** Se il metodo è già fissato, lascerei cadere la proposta di cambiarlo per l’analisi primaria. Resta essenziale capire quali errori lascia passare e quali misure buone sacrifica. Senza questa verifica, un buon MAE potrebbe descrivere solo una piccola parte delle misure tentate.

La [scheda disponibile, B.3 e B.12–B.15](documenti/01_Protocollo_Preregistrazione_Calendario.md?plain=1#L102-L122) ha data e impronte da compilare e soglie fra parentesi. Le impronte dei due script coincidono con il [rapporto tecnico](documenti/00_Rapporto_codice_e_test.md?plain=1#L174-L183). Questo identifica la versione esaminata. Dal repository non risulta se esista una copia definitiva datata e inviata al docente.

- **Prima del congelamento**, il piano prevede di fissare le soglie dopo il pilota su due persone esterne. Il pilota può rivelare che la procedura è impraticabile. Due persone non bastano a dimostrare che una soglia sia ottimale. Sostituire il minimo con un modello appreso richiederebbe di riscrivere il piano prima della raccolta.
- **A metodo congelato o raccolta avviata**, manterrei per H1 la procedura documentata. B.13 prevede già il confronto con tutte le HR disponibili e B.14 il confronto fra accettate e scartate. Un albero o soglie alternative rimangono analisi esplorative separate. Ogni deviazione va datata e motivata secondo B.15.

#### Dove si perde informazione

L’equivalenza logica dell’appunto è esatta. La critica sulle unità, presa da sola, è più debole. Il codice confronta ciascuna misura con il **proprio** limite. Movimento relativo e variabilità relativa della luce sono già rapporti adimensionali. Anche l’SNR è un rapporto fra potenze, espresso su scala logaritmica. Convertirli in punteggi facilita la decisione, ma non dimostra che a punteggi uguali corrisponda lo stesso rischio di errore.

| Dato di partenza | Trasformazione nella [versione esaminata](codice/synapse_mvp.py#L244-L294) | Cosa sfugge |
| --- | --- | --- |
| Movimento | Media degli spostamenti del centroide fra frame, divisi per la distanza fra gli occhi. Per il rapporto medio `m`, il punteggio è `1 − m / 0,06`. | La media attenua gli scatti brevi. Una rotazione può cambiare i pixel inquadrati spostando poco il centroide. |
| Luce | Si calcola `Y = 0,299 R + 0,587 G + 0,114 B`, poi `l = deviazione standard(Y) / media(Y)`. Il punteggio è `1 − l / 0,10`. | Un’immagine scura e stabile può avere un buon punteggio. Il rapporto non misura i lux e può mascherare variazioni di colore. |
| SNR | Il rapporto fra potenze diventa `d = 10 log₁₀(P_dentro / P_fuori)` in dB. Il punteggio è `0,50 + d / 12`. | Conta dove si centra la banda. Un picco spurio forte può ricevere un punteggio molto alto. |

I tre punteggi sono limitati all’intervallo [0, 1]. A **0,50** la regola equivale esattamente a richiedere insieme **m ≤ 0,03**, **l ≤ 0,05** e **SNR ≥ 0 dB**, per valori finiti. La conversione in dB conserva l’ordine dei rapporti positivi. A 0 dB la potenza dentro la maschera e quella fuori sono uguali nella banda considerata. La [validità finale](codice/synapse_mvp.py#L369-L414) richiede anche dati sufficienti, durata di almeno 13,5 s, HR fra 42 e 210 bpm e nessun intervallo fra frame rilevati superiore a 0,25 s.

**Che cosa cambia davvero con le trasformazioni?** A soglia 0,50, raddoppiare l’ampiezza della rampa SNR cambierebbe i punteggi intermedi ma lascerebbe identico il limite di 0 dB. Cambiare invece la frequenza su cui si centra la maschera può ribaltare la decisione. È qui che concentrerei la critica.

Sopra soglia il minimo esprime quanto il criterio peggiore sia vicino al limite sulla scala scelta. Con `(0.60, 1, 1)` e `(0.60, 0.60, 0.60)` ottengo lo stesso SQI, pur avendo situazioni diverse. **0,60 non significa il 60% di probabilità di aver misurato bene.** Una media pesata introdurrebbe un’altra scelta, la compensazione. Con pesi uguali `(0.20, 1, 1)` darebbe 0,73 e passerebbe. Il minimo è difendibile se si vuole proprio il veto di ciascun criterio.

#### Il passaggio intermedio dell’SNR

Nel [paper di de Haan e Jeanne, 2013](Papers/Robust_Pulse_Rate_From_Chrominance-Based_rPPG%20%28SNR%20index%29.pdf), figura 3 ed equazione 19, pp. 2881–2882, **il rapporto segnale/rumore (SNR) è già una misura derivata**. La trasformazione successiva in `s_snr` e la combinazione con luce e movimento sono scelte di SYNAPSE.

| Passaggio | Paper, prova su soggetti fermi | SYNAPSE |
| --- | --- | --- |
| Come si sceglie la fondamentale | Picco del PPG a contatto registrato in sincrono, proprio per evitare che un picco video sbagliato si premi da solo. | Picco di Welch trovato sul POS filtrato. Il [calcolo dell’SNR](codice/synapse_mvp.py#L388-L400) usa poi il POS prima del passa-banda. |
| Come si somma la potenza | Equazione su 30–240 bpm. La figura indica 5 bin sulla fondamentale e 10 attorno a 2f₀, con FFT a 512 punti. | 42–240 bpm, maschere di ±0,1 Hz attorno a f₀ e 2f₀, limitate alla banda. Oltre 120 bpm il centro della seconda maschera cade fuori banda. |
| Domanda a cui risponde | Quanta energia del video è concentrata sul ritmo indicato dal sensore indipendente? | Quanta energia è concentrata sul ritmo che la webcam ha scelto? |

Chiamerei la seconda misura **SNR spettrale senza riferimento, adattato da de Haan e Jeanne**. È utilizzabile in tempo reale. Da sola, la concentrazione spettrale non identifica l’origine fisiologica del picco.

#### Un caso in cui la distinzione cambia il verdetto

Ho costruito 15 s di RGB sintetico con polso a 72 bpm, nessun movimento e un disturbo sinusoidale a 1,6 Hz nel solo canale verde. Ho eseguito le funzioni del progetto a partire dalle medie RGB.

| Prova sintetica | HR stimata | SNR sul picco stimato | SQI | Esito |
| --- | ---: | ---: | ---: | --- |
| Solo polso | 72,00 bpm | +21,84 dB | 0,983 | Accettata |
| Stesso polso e disturbo | 95,97 bpm | +4,92 dB | 0,910 | Accettata |

Nella seconda prova, lasciando invariato il segnale e centrando la stessa maschera sui **72 bpm noti**, l’SNR scende a **−5,05 dB**. A quella frequenza la finestra sarebbe scartata. Ho isolato l’effetto della centratura, senza tentare di riprodurre tutta la procedura del paper. La prova mostra che il filtro può accettare un picco sbagliato. Per sapere quanto spesso accada servono dati reali.

<details>
<summary>Riprodurre le due prove in Python dalla cartella codice</summary>

```python
import numpy as np
import synapse_mvp as sm

t = np.arange(450) / 30
polso = np.sin(2 * np.pi * 1.2 * t)[:, None]
disturbo = np.sin(2 * np.pi * 1.6 * t)[:, None]
for amp in (0, 0.003):
    rgb = np.array([150, 110, 90]) * (
        1 + 0.004 * polso * [0.33, 0.77, 0.53] + amp * disturbo * [0, 1, 0]
    )
    r = sm.analyze_hr_window(t, rgb, np.zeros(len(t) - 1))
    _, rgb_u = sm.resample_uniform(t, rgb)
    snr_72 = sm.snr_de_haan(sm.pos_wang2017(rgb_u), 30, 1.2)
    print(r["hr_bpm"], r["snr_db"], r["sqi"], r["valid"], snr_72)
```

</details>

Anche l’errore opposto conta. Nei [test sintetici del progetto](codice/rapporto_test_output.txt#L48-L53) a 109,0 bpm viene scartata una stima di 108,6 bpm. A 119,6 bpm lo scarto evita invece di accettare 65,4 bpm. Per decidere se il filtro convenga servono entrambi i tipi di caso e i loro denominatori.

> **Appunto.** Una misura scartata trascina con sé tutte le finestre che la contengono. Quindi si potrebbe usare un albero di decisione.

**Correggerei il primo passaggio.** Ogni secondo circa il [programma ricalcola la finestra](codice/synapse_mvp.py#L727-L756) sui frame disponibili. Un disturbo può far fallire più finestre sovrapposte, ma il programma non cancella un campione al primo scarto e non propaga automaticamente l’esito. La regola attuale è già un classificatore deterministico, rappresentabile con un albero scritto a mano. Imparare le soglie dai dati è una proposta diversa, da valutare al punto 4.

### 3. Struttura dello studio

> **Appunto.** Dalla mesh si passa a POS, al filtraggio e al picco. Riducendo il segnale a un solo valore di HR si perde informazione. Sarebbe meglio valutare direttamente il segnale con una PPG grezza sincrona?

**La perdita d’informazione è reale.** Una sinusoide a 72 bpm e un’onda di polso irregolare con lo stesso picco dominante possono dare la stessa stima. [Woelk et al., 2026, tabella 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC13106271/) offrono un esempio concreto. Con 77 partecipanti e riferimento ECG, la loro configurazione POS con demodulazione HRVCam raggiunge uno scarto assoluto medio di 1,67 bpm sulla HR media per registrazione, mentre la correlazione media delle traiettorie istantanee è 0,56. Il dato illustra la differenza tra media e andamento nel tempo. La loro elaborazione non coincide con quella di SYNAPSE.

Distinguerei quindi le domande sperimentali.

| Cosa voglio sapere | Misura che mi serve | Giudizio sullo studio |
| --- | --- | --- |
| Quando SYNAPSE dà una lettura valida a riposo, quanto concorda con il display? | Coppie webcam–display agli avvisi, errore e quota delle letture utilizzabili. | È la domanda di H1. Il disegno appaiato e la HR della webcam nascosta all’operatore sono scelte sensate. |
| POS ricostruisce bene il polso, anche quando il ritmo cambia? | Traccia rPPG e PPG grezza sincronizzate. Confronto di frequenza, battiti mancati o aggiunti e differenze fra intervalli, dopo aver specificato come gestire il ritardo. | È la verifica che proponi. Il display da solo non permette di farla. |
| La variabilità del polso riproduce la variabilità cardiaca? | Intervalli del polso confrontati con intervalli R–R da ECG sincronizzato. | RMSSD e SDNN da webcam restano esplorativi. L’accordo sulla frequenza media non valida questi indicatori. |

**Rivedrei l’idea di sincronia.** ECG, pressione e PPG riflettono eventi diversi. Il picco R precede l’arrivo periferico dell’onda di polso. Volto e dito hanno tempi di arrivo e morfologie differenti. Servono orologi allineati e una regola per trattare ritardo fisiologico e latenza strumentale. Pretendere la sovrapposizione punto per punto penalizzerebbe anche una buona ricostruzione del ritmo.

> **Appunto.** Senza HR continua non si possono allineare le finestre. Se la HR rimane costante, il problema diventa irrilevante. Si potrebbe controllare quanto varia il pulsossimetro durante la sessione.

**L’obiezione è fondata per l’allineamento, troppo forte per il confronto puntuale.** Il [registro manuale](codice/synapse_mvp.py#L535-L603) salva l’istante previsto dell’avviso separatamente dal tempo di digitazione. L’[abbinamento](codice/synapse_analisi_statistica.py#L166-L193) cerca la riga della stessa persona e sessione più vicina all’avviso entro 1 s. I 20 s sono concessi per trascrivere il numero visto all’avviso. Non equivalgono a 20 s di tolleranza fra i due strumenti.

A 60 e 90 s potrei leggere entrambe le volte 72 bpm e aver avuto un’accelerazione a 84 bpm fra 76 e 83 s. La finestra webcam che termina a 90 s la intercetta. Il display potrebbe essere già tornato a 72. Anche avere la serie continua del display aiuterebbe solo in parte se ignorassi la sua media interna e il ritardo di aggiornamento.

**Terrei la tua proposta come controllo descrittivo.** Per ciascuna persona annoterei modello dello strumento, letture presenti su nove, minimo e massimo del display e variazioni assolute fra avvisi consecutivi disponibili, indicando i salti per dati mancanti. Una dispersione ampia segnala che l’allineamento merita attenzione. Una dispersione piccola non garantisce stabilità fra gli avvisi. Eviterei sia di estendere il numero letto ai 30 s successivi sia di escludere dopo l’analisi le persone più variabili.

#### Come leggere H1 senza sovrastimare il risultato

1. **Chi entra.** Nel [pilota](documenti/01_Protocollo_Preregistrazione_Calendario.md?plain=1#L131-L132) servono almeno 6 letture **valide** su 9 per persona e durata entro 15 minuti. Nello studio B.10 seleziona la prima sessione con almeno 6 letture **abbinate** su 9. È possibile avere sei abbinamenti e una sola finestra valida. Riporterei sia le persone con sessione ammessa sia quelle che contribuiscono al MAE.
2. **Su che cosa si calcola l’errore.** Il [MAE primario](codice/synapse_analisi_statistica.py#L324-L401) dà lo stesso peso a ciascuna coppia valida. Chi ne ha nove pesa nove volte chi ne ha una. Il [bootstrap](codice/synapse_analisi_statistica.py#L285-L305) ricampiona le persone con le loro letture, 5.000 volte con seme 2027. Tiene conto del raggruppamento e conserva questa ponderazione. Guarderei anche i MAE individuali.
3. **Quando si può giudicare.** Per [B.4–B.5](documenti/01_Protocollo_Preregistrazione_Calendario.md?plain=1#L110-L111), sotto dieci persone analizzabili i risultati restano descrittivi, senza giudizio su H1. Lo script può stampare un esito già con tre coppie valide di due persone. Controllerei il numero di persone prima di riportarlo. Con campione sufficiente, H1 è soddisfatta se l’estremo superiore dell’IC 95% del MAE è ≤ 5 bpm. Con MAE ≤ 5 e limite superiore > 5 resta indimostrata. Con MAE > 5 il criterio fallisce.
4. **Quanto costa il filtro.** Mostrerei per persona la sequenza *previste → inserite → abbinate → HR disponibile → valide*. Per esempio, con 9 previste, 6 abbinate e 5 valide la copertura fra le abbinate è 83%, mentre si ottiene una misura valida solo al 56% degli avvisi previsti. Riporterei entrambe le frazioni, separate dalla percentuale di finestre valide al secondo.

Per interpretare il MAE guarderei anche il bias e i limiti di accordo per misure ripetute di [Bland e Altman, 2007](https://doi.org/10.1080/10543400701329422). Due serie possono avere correlazione perfetta e differire sempre di 8 bpm. Inoltre l’[IC di Pearson](codice/synapse_analisi_statistica.py#L229-L235) usa il numero delle coppie come se fossero indipendenti. Gli darei poco peso con nove osservazioni ripetute per persona.

### 4. Valore aggiuntivo del ML

> **Appunto.** Una rete potrebbe cogliere dalla mesh informazioni impercettibili, anche senza supervisione. Con molti dati di qualità mi aspetto risultati migliori. Vale la pena ripetere il confronto? Per la qualità potrebbe bastare una rete con pochi parametri.

**Condivido la priorità che dai alla selezione delle letture.** Rivedrei tre premesse del ragionamento.

- **Cosa vede il modello.** I punti della mesh descrivono soprattutto la geometria. Il segnale che POS sfrutta dipende dalle piccole variazioni di colore dei pixel. Una rete che riceve solo coordinate perde proprio quell’informazione. Può imparare movimenti o artefatti, ma trovare una struttura ricorrente senza supervisione non basta a identificarla come polso.
- **Quanto contano i dati di addestramento.** Nella tabella del punto 1, PhysNet addestrata su PURE ottiene 0,98 contro 4,00 bpm di POS su UBFC-rPPG e 13,93 contro 12,36 su MMPD. I dati abbondanti aiutano se gli esempi rappresentano anche le condizioni d’uso. Non darei per scontato che una rete preaddestrata vinca su questa webcam.
- **Che cosa significa “valida”?** Se addestro sul campo `valid_flag`, premio il modello che copia la regola esistente, errori compresi. Per sapere se seleziona meglio, userei l’accordo osservato col pulsossimetro. Il modello imparerebbe a prevedere quell’accordo, risentendo anche degli errori del riferimento.

#### L’unico confronto ML che farei

**Domanda.** A parità di letture trattenute, un albero piccolo riduce l’errore rispetto alla regola fissa sulle persone mai viste?

1. Mantengo gli stessi abbinamenti e i vincoli tecnici comuni su durata, buchi e HR. Considero anche le finestre scartate dai tre sottoindici se hanno HR e riferimento disponibili. Le finestre senza stima restano nel conteggio delle perdite. Per ricavare le caratteristiche risalgo alla riga webcam usata per l’abbinamento.
2. Come ingressi uso solo `motion_iod`, `luma_std_ratio` e `snr_db`. Come bersaglio esplorativo riprendo la proposta iniziale, **errore assoluto della singola coppia < 5 bpm**. Il valore esattamente pari a 5 appartiene all’altra classe. H1 riguarda invece l’IC del MAE complessivo. Il valore del pulsossimetro serve a definire l’etichetta e a valutare il risultato. Escludo dagli ingressi quel valore e ogni variabile calcolata dall’errore.
3. Parto da un albero di classificazione poco profondo, con complessità fissata prima. Lascio fuori a turno una persona con tutte le sue letture (*leave-one-subject-out*). Ogni scelta di soglia si fa sulle sole persone di addestramento. Se gli errori grandi provengono quasi tutti da una persona, mi fermo al confronto descrittivo delle regole.
4. Confronto le previsioni sulle persone escluse dall’addestramento. Riporto **copertura, MAE delle accettate, letture con grande errore accettate e letture accurate scartate**, anche per persona. Scelgo sui dati di addestramento la soglia per avvicinarmi alla copertura dell’SQI. Se sul test le coperture divergono, mostro entrambe e la curva errore–copertura, senza attribuire al modello un vantaggio perché scarta di più.

Le 90–135 letture teoriche appartengono a 10–15 persone, prima di perdite e scarti. È facile addestrare un albero su cento righe. È molto più difficile dimostrare che le soglie funzioneranno sulla prossima persona. È il motivo per cui partirei dal confronto previsto in B.13–B.14 e terrei l’albero come esperimento separato. Un esempio del rischio di dividere le righe della stessa persona fra addestramento e prova, su dati di un altro ambito, è in [Tougui et al., 2021](https://doi.org/10.4258/hir.2021.27.3.189).

## Miglioramenti ML

### 1. Pipeline per la stima di HR

> **Appunto.** Il confronto con CHROM e verde è fondamentale. Potrei giustificare POS con la scarsità dei dati o con il minor costo per un’applicazione in background, ad esempio per lo stress.

La letteratura del punto 1 basta a **motivare la scelta**. Per affermare che POS sia migliore su questa webcam servirebbe un confronto sugli stessi ingressi, con identici riferimenti e criteri di inclusione. Il campione piccolo limita l’addestramento locale. Restano possibili modelli preaddestrati. Il costo è una motivazione verificabile misurando uso della CPU, tempo di elaborazione e frame persi sull’intera pipeline, Face Mesh compreso.

Toglierei l’esempio dello stress proporzionale alla HR. Una frequenza elevata ha molte cause e qui manca una misura indipendente dello stress. Non avrei modo di verificare quell’inferenza.

**Quali confronti si possono ancora fare?** Il [protocollo A.8](documenti/01_Protocollo_Preregistrazione_Calendario.md?plain=1#L70-L75) cita le medie di colore fra i dati salvati. Il [CSV effettivo](codice/synapse_mvp.py#L757-L773) contiene HR e indicatori di qualità, senza la serie RGB per frame né il segnale POS. Da quel CSV non posso rieseguire GREEN o CHROM. Per un confronto userei video pubblici autorizzati oppure, in una prova futura pianificata, calcolerei i tre metodi in parallelo in memoria.

### 2. Parametri della funzione di classificazione

> **Appunto.** «Quali parametri sono da controllare? Meno sono più l’addestramento diventa semplice.»

Terrei i tre parametri attuali prima delle rampe. Per capire se servono tutti, toglierei **un criterio alla volta** mantenendo fermi i vincoli tecnici. Per ciascuno conterei quante letture recupero, da quante persone provengono e quale errore hanno. Un criterio che non recupera alcuna lettura potrebbe fallire sempre insieme a un altro. Questo campione non ne dimostrerebbe l’inutilità.

Userei `valid_flag` e `motivo_scarto` per ricostruire la regola originale. I numeri nel CSV sono arrotondati. Un valore mostrato come 0,500 può essere appena sotto soglia nel calcolo. Inoltre la voce [«scartate dall’SQI» nello script](codice/synapse_analisi_statistica.py#L378-L401) include qualunque `valid_flag = 0` con HR presente. Separerei gli scarti per buco tra frame o HR fuori intervallo prima di attribuire un effetto al solo SQI.

### 3. Soglie della funzione di classificazione

> **Appunto.** «Questo problema si risolve da solo con l’addestramento».

L’albero trova tagli che separano bene gli esempi disponibili secondo la funzione scelta. Resta a me stabilire quanto costa accettare una misura sbagliata rispetto a perderne una buona. Con pochi soggetti un solo partecipante può spostare il taglio. Guarderei quanto cambiano soglie e copertura lasciando fuori a turno ogni persona. Se cambiano molto, preferirei la regola fissa.

Anche la soglia globale dell’SQI è una scelta sostanziale. Alzarla da 0,50 a 0,75 porterebbe contemporaneamente i limiti a **0,015 per il movimento, 0,025 per la luce e +3 dB per l’SNR**. Una curva ottenuta muovendo solo quel cursore non dice quale dei tre cambiamenti sia utile.

### 4. Riferimento migliore

> **Appunto.** Preferirei un pulsossimetro che esporti PPG grezza. Un ECG mi sembra eccessivo. Dovrei rifare tutte le misure?

Per studiare il segnale POS sceglierei una traccia PPG grezza con tempi di campionamento accessibili e sincronizzazione verificabile. Per validare la misura della variabilità cardiaca (HRV) sceglierei l’ECG. Se esistono già sessioni col display, restano utilizzabili per la domanda originaria. Una nuova acquisizione servirebbe per la domanda sulla forma d’onda. Andrebbe prevista anche l’estrazione della traccia webcam da confrontare. Cambiare solo il sensore lascerebbe mancante metà del confronto.

### 5. Luxmetro

> **Appunto.** Forse bastano un’immagine nitida e una luminanza stabile.

Considererei il luxmetro secondario in una stanza fissa. Nitidezza, illuminamento e stabilità temporale descrivono proprietà diverse. Una ripresa a bassa esposizione può essere perfettamente stabile e avere rumore elevato. [Guler et al., 2022](https://doi.org/10.1007/s13246-022-01175-7) hanno osservato effetti dell’intensità e della disposizione della luce sul segnale verde. Terrei fissi posizione e distanza della lampada, controllerei ombre, riflessi e saturazione e verificherei nel log se il driver ha accettato il blocco di esposizione e bilanciamento del bianco.

### 6. Più persone

> **Appunto.** «Più persone = Più meglio SEMPRE».

In una nuova raccolta, a parità di qualità, darei priorità a persone diverse rispetto ad altre finestre sovrapposte sulle stesse persone. Aumentare il numero di volontari molto simili nella stessa stanza lascia aperto il problema della generalizzabilità. Nello studio attuale rispetterei la regola di arresto B.5, senza aggiungere partecipanti dopo aver visto l’IC. Controllerei soprattutto se gli scarti si concentrano su poche persone.

### 7. Validazione offline su dataset pubblici

> **Appunto.** Un sistema deterministico non impara da più dati. Un classificatore addestrato altrove potrebbe scartare i video locali perché diversi. Con sole tre variabili dovrebbero bastare i dati raccolti.

La prima frase è corretta se parlo di addestramento. **Anche un algoritmo deterministico beneficia di una verifica esterna** perché posso scoprire condizioni in cui fallisce. Il timore sulle differenze fra dataset è fondato anche per l’SQI fisso, soprattutto se cambiano frame rate e illuminazione. Tre ingressi possono produrre molti tagli diversi. Conta quante persone forniscono esempi di entrambi gli esiti.

Userei [UBFC-rPPG](documenti/04_Checklist_Rischi_PianoB.md?plain=1#L105-L145) come controllo separato. Il [percorso video](codice/synapse_mvp.py#L990-L1010) media la HR di riferimento sui 15 s nominali, mentre nello studio locale si legge un display. Non accorperei i due MAE. Se uso UBFC per scegliere le soglie, devo tenere fuori altri soggetti per verificarle e dichiarare quel cambio rispetto al Piano B.

### 8. Ritardo del pulsossimetro

> **Appunto.** A riposo gli darei poca importanza.

Gli darei bassa priorità come **correzione numerica** e alta priorità come **limite da documentare**. Cercherei nel manuale del modello la durata della media e la frequenza di aggiornamento. Il campo `ritardo_s` misura il tempo dall’avviso previsto alla conferma del valore digitato. Su nove letture distanziate eviterei di cercare a posteriori lo spostamento che minimizza il MAE.

### 9. Stima dell’incertezza

> **Appunto.** Un classificatore potrebbe dare un numero fra zero e uno proporzionale alla fiducia e risolvere anche il problema dell’incertezza.

Una foglia dell’albero con 9 successi su 10 restituisce una frequenza empirica di 0,90. Se le dieci letture vengono da pochissime persone, il valore può essere instabile. Anche l’uscita di una rete va [verificata per calibrazione](https://arxiv.org/abs/1706.04599). Se fosse ben calibrata, 0,90 riguarderebbe la probabilità di restare entro la tolleranza definita. Non direbbe di quanti bpm potrei sbagliare nel restante 10% dei casi. Per ora mostrerei errori osservati e numerosità per gruppo, evitando intervalli individuali privi di verifica.

### 10. Selezione adattiva della regione di interesse

> **Appunto.** La lascerei per ultima. In fondo si tratta di applicare lo stesso algoritmo a più superfici.

Concordo sulla priorità. Il passaggio difficile è decidere come pesare segnali che possono avere picchi diversi. Privilegiare sempre la regione con SNR più alto può selezionare il disturbo più regolare. In [Woelk et al., tabella 3](https://pmc.ncbi.nlm.nih.gov/articles/PMC13106271/) le due configurazioni con regioni multiple hanno avuto scarti sulla HR media maggiori delle corrispondenti configurazioni a regione unica. Prima di introdurre pesi adattivi, confronterei fronte, singole guance e loro unione sulle stesse finestre, con una regola di confronto fissata in anticipo.

## Domande per l’ingegnere

### 1. Minimo o combinazione pesata?

> **Appunto.** Entrambi perdono informazione e i pesi vanno giustificati.

Sì, ma la perdita riguarda il riassunto numerico. Per applicare tre veti il minimo conserva esattamente la decisione richiesta. Il CSV conserva anche le tre misure e i motivi di scarto. Terrei il minimo finché non ho evidenza che sia utile permettere a un criterio buono di compensarne uno cattivo.

### 2. Le soglie dipendono poco dagli fps?

> **Appunto.** Mi aspetto una dipendenza debole.

Per il [movimento fra frame](codice/synapse_mvp.py#L455-L459) la dipendenza è diretta. A velocità costante di 0,60 distanze interoculari al secondo, a 30 fps misuro 0,020 per frame e passo. A 15 fps misuro 0,040 e supero il limite di 0,030. Il ricampionamento RGB avviene a parte. Guarderei `fs_eff` insieme agli scarti per movimento. Per luce e SNR gli effetti dipendono anche da esposizione, campionamento irregolare e spettro. I valori attuali sono ipotesi tecniche da verificare.

### 3. Una lettura ogni 30 s basta per H1?

> **Appunto.** Cambia la risoluzione temporale, mentre l’accuratezza resta uguale. Non estenderei una lettura a tutto l’intervallo.

L’ultima cautela è corretta. La cadenza non cambia da sola l’accuratezza dello strumento, ma cambia quali momenti entrano nel MAE e quanto bene ne stimiamo il valore. Gli avvisi ogni 30 s consentono il confronto previsto a riposo. Restano ignoti gli errori fra avvisi e la differenza tra le finestre effettive dei due strumenti.

### 4. Sostituire l’SQI con un albero su circa cento esempi?

> **Appunto.** Lo consiglierei perché l’addestramento sembra semplice.

Lo proverei soltanto se esistono abbastanza esempi di grande errore distribuiti fra persone diverse. Il primo risultato utile è capire se la regola attuale esclude soprattutto misure peggiori. Se una regola più semplice dà lo stesso errore e copertura comparabile sulle persone escluse dall’addestramento, sceglierei quella. H1 resta legata alla procedura fissata.

### 5. Compressione, autofocus e frequenza di rete sono trascurabili?

> **Appunto.** Face Mesh viene prima di tutto. L’autofocus può aiutare e i 50 Hz sono lontani dalla banda cardiaca. Controllare tutto mi sembra eccessivo.

Limiterei i controlli, ma **un volto ben tracciato può avere un segnale cromatico inutilizzabile**.

- La [compressione](https://doi.org/10.1109/JBHI.2025.3526837) può attenuare variazioni di colore molto piccole. Verificherei il formato effettivo della webcam prima di supporre che comprima i frame.
- L’autofocus regola la messa a fuoco. Il tracciamento del volto è un altro compito. Se la messa a fuoco oscilla, possono cambiare i bordi e i pixel mediati nelle regioni. La bloccherei solo se osservassi questo problema a distanza fissa.
- La frequenza di rete e quella della modulazione ottica possono differire. Una lampada con oscillazione a 100 Hz, campionata idealmente a 30 fps, produce un alias a 10 Hz, fuori banda. A 24,5 fps lo stesso calcolo dà `|100 − 4 × 24,5| = 2 Hz`, cioè 120 bpm. È un esempio di possibilità fisica. L’entità reale dipende anche dall’esposizione e dal sensore.

Prima di studiare ogni disturbo farei una breve prova su una superficie uniforme sotto la stessa lampada, con le impostazioni dello studio. Con una regione fissa scelta manualmente, fuori da Face Mesh, guarderei il ritmo reale dei frame e lo spettro dei tre canali prima di POS. Un picco persistente in banda su una superficie inerte merita attenzione.

### 6. Quali conclusioni reggono?

> **Appunto.** H1 mi sembra ottenibile. Non la estenderei alla popolazione generale.

Condivido il limite sulla generalizzazione. Sospenderei il giudizio sulla probabilità di riuscita. I 23 test sintetici superati verificano il software in casi costruiti. Nel [fascicolo, §§5–7](documenti/03_Fascicolo_FAST2027.md?plain=1#L96-L155) i risultati sul campione sono ancora da compilare.

Per decidere quanto peso dare all’esito, guarderei insieme tre risultati **sulle stesse persone**.

| Domanda per la mia valutazione | Dato da leggere |
| --- | --- |
| Quanto concordano le letture accettate con quel pulsossimetro? | MAE, IC 95% e numero di persone con almeno una lettura valida. |
| Quante occasioni di misura restano utilizzabili e per chi? | Valide su previste e su abbinate, totali e per persona. |
| Che beneficio dà la selezione? | MAE sulle accettate, su tutte le stime disponibili e sulle scartate con HR, distinguendo gli scarti tecnici. |

Se il primo risultato è buono e il secondo scarso, l’accordo riguarda un sottoinsieme ristretto. Se anche il terzo mostra poca differenza, manca il motivo empirico per attribuire il risultato all’SQI. **È possibile soddisfare H1 e avere ancora dubbi fondati sull’utilità del filtro.**
