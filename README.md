# OverRam

**Un'AI gratis sul tuo Mac, senza impazzire.** ([English](README.en.md))

Di solito servono guide lunghe e comandi, e poi scarichi un modello troppo stupido o troppo pesante. OverRam guarda il tuo Mac, ti propone la squadra di modelli adatta e la scarica.

**Advisor, la squadra.** Un modello leggero legge la domanda e decide chi lavora. Alle cose semplici risponde subito lui. Calcoli, codice e ragionamenti vanno al pesante. I testi lunghi si fanno insieme: il pesante dà le istruzioni, il leggero scrive, il pesante segnala cosa verificare.

**Modelli più grandi della memoria.** OverRam tiene nella RAM solo le parti che servono in quel momento e legge le altre dal disco. Esempio misurato: un modello da 23 GB su un computer con 16 GB di RAM.

![La pagina di OverRam: scegli quanta RAM ha il PC e vedi quale modello può usare](immagini/overram.png)

- **Ti dice cosa può usare il tuo PC.** Legge RAM, disco e scheda grafica, consiglia i modelli e li scarica con un tasto.
- **Legge i tuoi documenti e le tue foto.** Dentro un contratto di trenta pagine cerca i punti che servono, risponde e ti mostra la pagina da cui viene la risposta.
- **I conti li fa il computer, non il modello.** I modelli AI sbagliano i calcoli con aria sicura. Qui il modello decide che conto serve, OverRam lo esegue esatto e ti mostra i passaggi.
- **Si ricorda.** In una chat lunga tiene a mente i tuoi primi messaggi e ritrova gli altri quando la domanda ne parla. Puoi anche cercare una risposta in tutte le tue vecchie chat.
- **Costruisce programmi.** OverRam Code lavora nel terminale: legge i file di un progetto, li cambia e prova il risultato. Chiede sempre prima.
- **Resta tutto da te.** Domande, risposte, file e foto non escono dal computer. Internet serve per scaricare i modelli. Se accendi tu la ricerca su Wikipedia, le arrivano solo le parole da cercare.

È gratuita e libera. **Per ora è pronta per i Mac con chip Apple** (M1 o successivi). L'app vera chiede macOS 14 o successivo; Windows arriverà più avanti. L'interfaccia è in italiano, inglese, francese e spagnolo.

## Come si installa

1. **Python 3.9 o successivo.** Si scarica da [python.org](https://www.python.org/downloads/).
2. **OverRam.** In cima a questa pagina premi **Code**, poi **Download ZIP**. Estrai la cartella in un posto tuo. Se usi iCloud evita Documenti e Scrivania: proverebbe a caricare online i modelli, che pesano molti GB.
3. **Aprila.** Apri il Terminale, scrivi `sh` e uno spazio, trascina dentro il file `Avvia.command` e premi Invio. Con il doppio clic macOS blocca i file scaricati da internet.
4. **Nella pagina che si apre** premi **Impostazioni** in alto, vai in **Il mio PC** e premi **Fai analisi**. OverRam ti propone di installare il motore (circa 30 MB) e di scaricare i modelli adatti.

### Su Mac, come un'app vera

Con questo comando, scritto nel Terminale dentro la cartella di OverRam, l'app finisce in Applicazioni, con la sua icona e la sua finestra: niente browser e niente Terminale.

```bash
sh strumenti/app_mac.sh
```

### Cosa trovi nella finestra

Vale per l'app vera. In alto ci sono Chat, Code, Progetti e Impostazioni, e Code lavora dentro la finestra. Le conversazioni sono nell'elenco a destra, che si può nascondere. Se un pulsante non è chiaro fermaci sopra il mouse, senza cliccare: compare una spiegazione di poche parole. In breve:

- **Recenti:** le chat e le sessioni di Code restano salvate. Le riapri, le rinomini, le fissi in alto o le elimini. Con ⌘K cerchi in tutte.
- **Progetti:** in Chat raccolgono istruzioni e file che valgono per ogni chat del progetto. In Code sono le cartelle su cui lavori.
- **Impostazioni:** l'aspetto, la lingua, l'utilizzo, i modelli, il tuo PC, la prova con altri PC e come funziona.
- **Allegati:** con **+**, o trascinandoli, aggiungi testi, codice, PDF, documenti Word e foto.
  - **Documenti lunghi:** il testo intero resta sul disco e a ogni domanda il modello riceve solo i brani che la riguardano, anche se usi parole diverse da quelle del testo (chiedi «disdire» e trova «rinnovo»). Sotto la risposta trovi le fonti: il numero nel testo apre il brano, con la pagina. Per un riassunto può leggere tutto, una parte alla volta: ci vuole qualche minuto e l'app ti dice prima quanto. Un riassunto può saltare qualche dettaglio: per una scadenza o una clausola precisa fai una domanda diretta.
  - **Foto:** le guarda il modello leggero. La prima volta scarica un'aggiunta, da 0,2 a 0,9 GB secondo il modello.
  - **Scansioni:** sul Mac le legge il riconoscimento del testo di macOS, senza internet. La prima volta ci mette circa mezzo minuto.
- **Dettare a voce:** il microfono accanto a **Invia** trasforma in testo quello che dici. Sul Mac lo fa il computer, senza internet: la prima volta macOS chiede il permesso e può dover scaricare la lingua.
- **Lavori pronti:** in una chat nuova trovi frasi già iniziate, per esempio per correggere un testo, capire una lettera difficile o confrontare due scelte.
  - **Cifre ritrovate:** sotto la risposta OverRam dice se i numeri ci sono davvero nel punto citato, e nella fonte li evidenzia. Se uno manca te lo segnala: può essere un conto o un errore. Controlla solo i numeri, non se la frase è giusta.
- **Conti:** percentuali, IVA, rate, interessi, date, giorni fra due date, orari. Sotto la risposta, **Conti fatti dal programma** mostra ogni passaggio. Il calcolo è esatto, ma il modello può impostare male il problema: guarda i passaggi quando è importante.
- **Cerca nelle mie chat:** si accende dal menu **+** e cerca in tutte le tue chat e nei tuoi documenti. Non esce niente dal computer. Sotto la risposta trovi la chat da cui viene, e la apri con un clic.
- **Wikipedia:** si accende dal menu **+**, solo per quella chat. Sotto la risposta vedi cosa è stato cercato e i collegamenti alle voci.
- **Ascolta:** ogni risposta si può far leggere ad alta voce, con una voce installata sul computer.
- **Quanto è veloce davvero:** in **Il mio PC** un tasto misura i tuoi modelli. Il risultato resta lì, e se vuoi lo copi.
- **Altre app:** in **Generali** puoi far usare i modelli anche ad altri programmi del tuo computer, con un indirizzo compatibile con OpenAI e una chiave. Di base è spento.

Sopra il campo scegli chi risponde: **Pesante** ragiona meglio, **Leggero** è più veloce, con **Advisor** lavorano insieme. Appena scegli, il modello si accende: la spia lì accanto dice se è spento, si sta accendendo o è acceso, e con un clic lo spegni e liberi la memoria. Su un Mac con 16 GB la prima parola del pesante arrivava dopo 15 secondi, con il modello già acceso dopo meno di uno (una prova). Se tieni il mouse su Advisor una tendina spiega come lavora: il leggero risponde alle domande semplici e scrive i testi lunghi, il pesante fa i calcoli, il codice e i ragionamenti. Nel menu **Impegno** scegli quanto ragiona prima di rispondere (basso, medio, alto) e trovi gli altri modelli che il tuo computer può scaricare.

Se il modello è spento, OverRam lo accende quando cominci a scrivere, e fa rileggere la conversazione: così la risposta parte prima. **Esc** ferma una risposta. Se intanto sei in un'altra app, l'icona nel Dock salta quando la risposta è pronta o quando Code aspetta un tuo sì. Con ⌘+ e ⌘- cambi la grandezza del testo.

In **Utilizzo** vedi i token letti e scritti, la velocità media e quella dell'ultima risposta, per giorno e per modello. Sono misure del motore e restano in `utilizzo.json`, nella cartella di OverRam.

Le conversazioni stanno nella cartella `conversazioni`, in file leggibili solo dal tuo utente ma non cifrati. I documenti lunghi stanno lì accanto e si cancellano con l'ultima chat o progetto che li usa. Nel browser invece le chat spariscono quando chiudi la pagina, e dei file lunghi si legge solo la prima parte. Quando chiudi l'app i modelli lasciano la memoria. Serve il compilatore di Apple: se manca, macOS propone di installarlo. L'app usa i file di questa cartella, quindi se la sposti rilancia il comando.

Per togliere OverRam elimina la cartella (e l'app, se l'hai creata): modelli, motore, conversazioni e impostazioni stanno lì dentro. I progetti di OverRam Code sono a parte, nella cartella `OverRam` dentro la tua cartella utente.

## Quali modelli

Nel catalogo ci sono 30 modelli in 52 versioni: Qwen, DeepSeek, GLM, Muse, Gemma, gpt-oss, Mistral, Nemotron, Granite e altri. Arrivano da Hugging Face e ognuno scarica solo quelli che vuole. Come modello principale OverRam consiglia questi:

| RAM | Mac con chip Apple | PC senza scheda grafica | PC con scheda da 8 GB |
|---|---|---|---|
| 8 GB | Qwen3.5 4B | Qwen3.5 4B | Qwen4 35B, molto compresso |
| 12 GB | Qwen4 35B, molto compresso | Qwen4 35B, molto compresso | Qwen4 35B, molto compresso |
| 16 GB | Qwen4 35B, molto compresso | Qwen4 35B, molto compresso | Qwen4 35B, molto compresso |
| 24 GB | Qwen4 35B, qualità alta | Qwen4 35B, qualità alta | Qwen4 35B, qualità alta |
| 32 GB | Qwen4 35B, qualità alta | Qwen4 35B, qualità alta | Qwen3.8-Flash-Next, molto compresso |
| 48 GB | Qwen3.8-Flash-Next, compresso | Qwen4 35B, qualità piena | Qwen3.8-Flash-Next, qualità alta |
| 64 GB | Qwen3.8-Flash-Next, qualità alta | Qwen4 35B, qualità piena | Qwen3.8-Flash-Next, qualità alta |
| 96 GB | Qwen3.8-Flash-Next, qualità alta | Qwen4 35B, qualità piena | Qwen3.8-Flash-Next, qualità alta |
| 128 GB | DeepSeek V4.1 Flash, molto compresso | Qwen4 35B, qualità piena | Qwen3.8-Flash-Next, qualità alta |
| 192 GB | DeepSeek V4.1 Flash, compresso | Qwen4 35B, qualità piena | Qwen3.8-Flash-Next, qualità alta |
| 256 GB | DeepSeek V4.1 Flash, compresso | DeepSeek V4.1 Flash, qualità alta | DeepSeek V4.1 Flash, qualità alta |
| 512 GB | DeepSeek V4.1 Flash, qualità piena | DeepSeek V4.1 Flash, qualità alta | DeepSeek V4.1 Flash, qualità alta |

Con una scheda da 16 GB in su il consiglio è Muse Glimmer 1.5 30B, qualunque sia la RAM. Se sul disco restano meno di 30 GB propone modelli piccoli, come Qwen3.5 9B, e ti dice quanto spazio serve per averne uno più capace. In Impostazioni, **Prova altri PC**, puoi provare tutte le combinazioni.

I consigli sono calcolati, non misurati: partono dalla memoria, dal disco e dalla scheda. L'ordine di bravura segue l'[Artificial Analysis Progress Index](https://artificialanalysis.ai/evaluations/artificial-analysis-progress-index), letto il 28 dicembre 2026. "Compresso" vuol dire che il modello occupa meno spazio e perde un po' di precisione.

## OverRam Code

![Una sessione di OverRam Code nella finestra dell'app](immagini/code.png)

Si apre dalla sezione **Code** della pagina, nel terminale. Nell'app per Mac lavora anche dentro la finestra, e il tasto per il terminale resta. Descrivi cosa vuoi costruire o sistemare e il modello pesante lo fa, un file alla volta.

- **Decidi tu.** Prima di cambiare un file mostra le righe, prima di lanciare un comando mostra il comando, e aspetta il tuo sì.
- **Puoi tornare indietro.** `/annulla` rimette i file com'erano prima dell'ultima richiesta. Non disfa quello che hanno fatto i comandi.
- **Resta nel progetto.** Legge e scrive solo i file della cartella aperta. I comandi sono più liberi: possono leggere fuori dal progetto, ma scrivere solo lì e in poche cartelle di servizio. Leggili bene prima di dire sì.
- **Esc** ferma quello che sta facendo, **/** mostra tutti i comandi, **/esci** chiude e libera la memoria.

Chat e Code non lavorano insieme, perché riempirebbero la memoria: finché Code è aperto nel terminale la chat aspetta. Nell'app per Mac si danno il cambio da soli, appena uno dei due ha finito.

## Cosa aspettarsi

Un modello locale è meno bravo e più lento di quelli a pagamento su internet. Queste misure vengono da un Mac con chip Apple e 16 GB di RAM, con Qwen4 35B molto compresso. Sono prove singole:

| Lavoro | Tempo |
|---|---|
| Articolo da 400 parole | 59 secondi |
| Guida da 1000 parole | 2 minuti |
| Trovare e correggere tre errori in due file, con OverRam Code | 68 secondi |
| Creare e provare un programma da 75 righe, con OverRam Code | 99 secondi |

Con 8 GB di RAM si usano modelli piccoli: vanno bene per chiacchierare, riassumere e tradurre, ma nei programmi sbagliano spesso.

## Rispetto agli altri programmi

Anche [InferSSD](https://github.com/wici-ai/inferssd) usa modelli più grandi della memoria leggendoli dal disco. Il 30 dicembre 2026 abbiamo provato i due motori sullo stesso Mac con 16 GB, con lo stesso modello (Qwen4 35B molto compresso) e circa la stessa memoria. Sono i valori centrali di tre giri ciascuno:

| | OverRam (llama.cpp) | InferSSD |
|---|---|---|
| Scrive, su tre lavori diversi | da 11,7 a 12,7 token al secondo | da 12,3 a 14,7 token al secondo |
| Legge un testo lungo | 169 token al secondo | 239 token al secondo |
| Si accende in | 10 secondi | 4 secondi, dopo una prima volta da circa 3 minuti |
| Memoria usata | 4,2 GB | 4,5 GB |

InferSSD è più veloce: di poco a scrivere (dal 5 al 16%, meno di quanto cambiava lo stesso motore da un giro all'altro), di più a leggere e ad accendersi. Punta anche ai computer molto potenti. Ha anche un'app gratuita per Mac e Windows, WiCi Infer, che non abbiamo provato. OverRam punta su altro: sceglie i modelli per il tuo PC, li fa lavorare in squadra, cita le pagine dei documenti, costruisce programmi chiedendo il permesso e parla quattro lingue.

## Cosa è stato provato davvero

| Dove | Cosa | Come è andata |
|---|---|---|
| Mac con chip Apple e 16 GB, vero | Chat e OverRam Code con Qwen4 35B molto compresso, gpt-oss 20B e i Qwen3.5 | Funziona tutto |
| Lo stesso Mac | Domande su un PDF di 31 pagine, una bolletta fotografata, una scansione, ricerca su Wikipedia, misura della velocità | Funziona. Prove singole, con documenti preparati da noi |
| Lo stesso Mac, versione 1.2 | 24 conti scritti da noi, confrontati con la versione 1.1 | Con Advisor, una prova: 24 giusti contro 23, in 18 secondi di media invece di 39. Con il Leggero, tre prove: in media 19 contro 17, in 7 secondi invece di 13. Per i conti che contano usa Advisor |
| Lo stesso Mac, versione 1.2 | 8 domande su cose dette prima di molti messaggi lunghi | 8 giuste. In una prova simile, più breve, la 1.1 ne aveva 0 su 6 |
| Lo stesso Mac, versione 1.3 | Accensione alla scelta del modello, aspetto e testi nelle quattro lingue. Dettatura con voci registrate, in italiano e inglese | Funziona. Le traduzioni non le ha ancora riviste una persona di quelle lingue |
| Lo stesso Mac, versione 1.3.1 | 32 domande brevi al Leggero, 8 per ogni lingua | Risponde nella lingua della domanda 32 volte su 32. La 1.3 lo faceva 21 volte: spesso rispondeva in italiano a chi scriveva in inglese |
| Windows e Linux | Conti, ricerca nelle chat, documenti lunghi, foto, PDF, Wikipedia, dettatura, lingue e nuovo aspetto | Non ancora provati lì |
| Lo stesso Mac, senza usare la scheda grafica | Chat e OverRam Code con Qwen4 35B molto compresso, chat con Qwen3.5 4B | Funziona: circa 16 token al secondo, 11 lasciandogli solo due core |
| Lo stesso Mac | Chat e OverRam Code con una versione ridotta di Muse Glimmer 1.5 30B, il modello per chi ha una scheda da 16 GB in su | Risponde bene, ma lì è lento: gli serve la scheda |
| Lo stesso Mac | Il motore acceso su tutti i 30 modelli, con file vuoti della stessa forma al posto di quelli veri | Nessun errore di calcolo. Non dice quanto sono bravi o veloci |
| Linux (Ubuntu 26.04) in una macchina virtuale da 4, 6, 8 e 12 GB, senza scheda grafica | Installazione, download, chat e OverRam Code con i modelli piccoli | Funziona. Con 4 GB spiega che ne servono almeno 6 |
| Lo stesso Linux, con una scheda grafica simulata | Un modello piccolo diviso in tutti i modi possibili fra scheda e RAM | Funziona |
| 22 PC Linux emulati: 17 ARM da 4 a 512 GB e 5 Intel/AMD da 6 a 64 GB (Ubuntu 22.04) | Apertura, lettura della RAM, motore e consiglio. Modelli non accesi | Funziona |
| Programmi per Windows su CrossOver, senza scheda grafica | Installazione, chat e OverRam Code nel terminale con i modelli piccoli | Funziona. Su un Windows vero non è ancora stata provata, e nemmeno la finestra dell'app |
| 218 PC simulati nella pagina, con sistemi, schede, dischi e RAM diversi | Consigli, testi e disegni | Nessun errore |

**Non ancora provato:** le schede NVIDIA, AMD e Intel vere, e i modelli più pesanti di Qwen4 35B molto compresso. Per questi la memoria di lavoro è misurata accendendo il motore su quei file vuoti, la velocità è solo calcolata. Un PC vecchio senza scheda grafica può andare più piano di quanto abbiamo misurato qui. Se la usi su uno di questi PC, raccontalo in una segnalazione qui su GitHub.

## Domande frequenti

- **È brava come ChatGPT?** No. È più lenta e meno brava dei servizi a pagamento. Va bene per scrivere, riassumere, tradurre, fare domande a un documento e piccoli programmi. Per i lavori difficili un servizio online fa meglio.
- **Quanto costa?** Niente: nessun abbonamento e nessun account. Servono spazio sul disco (circa 26 GB per la squadra di un Mac da 16 GB), il tempo per scaricarla e un po' di corrente.
- **Funziona senza internet?** Sì, dopo aver scaricato motore e modelli. Solo la ricerca su Wikipedia ne ha bisogno, ed è spenta finché non la accendi.
- **Bastano 8 GB di RAM?** Sì, con modelli piccoli: vanno bene per testi e riassunti, nei programmi sbagliano spesso.
- **Quando arriva per Windows?** Più avanti. Il codice contiene già parti per Windows e Linux, ma su un Windows vero non è ancora stata provata, quindi per ora non la offriamo.

## Se qualcosa non va

- **La pagina non si apre:** copia nel browser l'indirizzo scritto nella finestra del terminale.
- **È molto lento:** chiudi le app pesanti, oppure scegli un modello più piccolo nel menu **Impegno** sopra il campo della chat, oppure in Impostazioni, **Modelli**.
- **Il download si ferma:** ripremi il tasto, riparte da dove era arrivato.
- **Il disco è pieno:** in Impostazioni, **Modelli**, il cestino elimina quelli che non usi.
- **Altro:** i dettagli degli errori sono nei file `motore.log`, `codice.log` ed `errori.log`, nella cartella di OverRam. Se apri una segnalazione su GitHub allegali, dopo aver controllato che non ci sia niente di privato.

## Per chi vuole metterci le mani

Come proporre una modifica è scritto in [CONTRIBUTING.md](CONTRIBUTING.md).

Solo Python, senza niente da installare. Il motore è [llama.cpp](https://github.com/ggml-org/llama.cpp).

| File | Cosa fa |
|---|---|
| `app.py`, `pagina.html` | il programma e la sua pagina |
| `consigli.py` | le regole che scelgono i modelli |
| `overram_code.py`, `schermo.py` | OverRam Code e il suo aspetto nel terminale |
| `conti.py` | la calcolatrice: esegue solo le operazioni di un elenco chiuso, mai codice scritto dal modello |
| `documenti.py`, `web.py` | la ricerca nei documenti lunghi, il controllo delle cifre e la ricerca su Wikipedia |
| `librerie/` | pdf.js di Mozilla, che legge i PDF nella pagina fuori dall'app per Mac |
| `utilizzo.py` | conta token e velocità, mai i testi |
| `codice_pagina.py`, `archivio.py`, `strumenti/Finestra.swift`, `strumenti/Voce.swift` | Code nella finestra, le conversazioni salvate, la finestra dell'app per Mac e la dettatura |
| `lingua.py`, `lingue.json` | le lingue: i testi nel codice sono in italiano, qui ci sono le traduzioni |
| `catalogo.json`, `strumenti/catalogo.py` | i modelli, e lo strumento che costruisce l'elenco |
| `motore.json` | la versione di llama.cpp da scaricare, con le impronte dei file |
| `test_app.py`, `test_code.py` | i controlli: `python3 test_app.py` e `python3 test_code.py` |

Per correggere una traduzione cambia `lingue.json`: accanto a ogni testo italiano ci sono inglese, francese e spagnolo. `python3 test_app.py` dice se ne manca una.

Per aggiungere un modello basta una riga in `strumenti/catalogo.py`, poi `python3 strumenti/catalogo.py`.

## Licenza e ringraziamenti

OverRam è distribuita con [licenza MIT](LICENSE). Ogni modello ha la sua licenza, scritta accanto al nome: leggila se lo usi per lavoro.

Senza llama.cpp e chi prepara i modelli compressi (Unsloth, ISTA-DASLab, bartowski e i produttori stessi) OverRam non esisterebbe. I PDF li legge [pdf.js](https://github.com/mozilla/pdf.js) di Mozilla (licenza Apache 2.0, in `librerie/`). L'aspetto di OverRam Code si ispira a Claude Code. OverRam è un progetto indipendente, non legato ad Anthropic né alle altre aziende citate. I marchi e i loghi, compresi quelli di Apple e Windows, sono dei rispettivi proprietari; Tux è di Larry Ewing.
