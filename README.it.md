<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Chiedi alla tua casa cosa dicono le tue email
</h1>

<p align="center"><b>Risponde a voce, riassume la tua giornata al mattino e agisce quando un'email lo dice.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Test"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Versione"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 o successivo">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iskanderjaiem/vigimail" alt="Licenza MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · Italiano · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

*Quando arriva il mio pacco? Cosa mi resta da pagare? A che ora parte il mio treno lunedì?* Le tue email lo sanno. Ora la tua casa può dirtelo.

**Vigimail è un'integrazione per [Home Assistant](https://www.home-assistant.io) che legge la tua casella con l'IA che scegli tu.** Fai una domanda, ascolta la tua giornata a colazione o collega un'email a una scena. Tutto avviene in una pagina del menu, senza una riga di codice.

Funziona con Gmail, iCloud, Yahoo, Proton Mail e la maggior parte delle caselle con IMAP. L'IA la scegli tu: Google Gemini, OpenAI, Claude o un modello locale con Ollama.

<div align="center">

![Una domanda su un pacco riceve la sua risposta. Poi una frase collega i prossimi pacchi a uno script, 10 minuti prima che arrivino](docs/images/ask.gif)

</div>

## Chiedere, ascoltare, agire

**Chiedere.** Scrivi una domanda nella pagina di Vigimail o falla all'[assistente vocale](https://www.home-assistant.io/voice_control/) di casa, su un dispositivo vocale o sul telefono. Ottieni il giorno, l'ora o l'importo. Se le tue email non lo dicono, Vigimail te lo dice.

**Ascoltare.** Ogni mattina un altoparlante può riassumere la tua giornata in poche frasi: le consegne, gli appuntamenti, chi aspetta una risposta, cosa resta da pagare. Scegli tu l'ora e la stanza. Può aspettare che entri qualcuno, e tace quando non c'è nulla di importante.

**Agire.** Scrivi *Quando è previsto un pacco, attiva la scena Consegna 10 minuti prima*. Vigimail trova queste email, mostra cosa ha capito e crea una normale automazione che puoi aprire e modificare. Se un'altra email sposta la consegna, la casa si adegua.

![La pagina di Vigimail: la risposta a una domanda, le novità del giorno, ciò che ti aspetta e ciò che è in arrivo](docs/images/page.png)

## 10 idee per cominciare

| | Chiedi, o scrivi | La tua casa |
| ---: | --- | --- |
| 1 | *Quando arriva il mio pacco?* | dice il giorno e la fascia oraria, qualunque sia il negozio o il corriere |
| 2 | *Com'è la mia giornata?* | racconta le consegne, gli appuntamenti e ciò che è urgente. Da sola ogni mattina, se vuoi |
| 3 | *Cosa mi resta da pagare?* | elenca le bollette che ti aspettano, con l'importo e l'ultimo giorno |
| 4 | *Chi aspetta una mia risposta?* | nomina le persone, non le newsletter |
| 5 | *A che ora parte il mio treno lunedì?* | trova il biglietto, anche se comprato due mesi fa. Chiedi anche il codice di prenotazione |
| 6 | *Quando è previsto un pacco, attiva la scena Consegna 10 minuti prima* | lo fa per ogni pacco, anche quando la fascia oraria cambia |
| 7 | *Quando la mia bolletta di internet supera 40 €, accendi la lampada della scrivania* | segue qualsiasi importo che torna nelle tue email: un prezzo, una tariffa, un saldo |
| 8 | *Avvisami se il rapporto del backup notturno non arriva* | si accorge dell'email che manca |
| 9 | *Metti i miei turni di lavoro nel calendario* | lo tiene aggiornato, per il tuo tablet a muro e la tua sveglia |
| 10 | *Quando viene annunciata un'interruzione di corrente, carica la batteria la sera prima* | si prepara mentre pensi ad altro |

Le domande da 1 a 5 funzionano anche a voce. Usa parole tue, nella tua lingua. Chiunque scriva e comunque sia fatta l'email, l'IA trova i giorni, le ore e gli importi, e Vigimail li verifica nell'email.

## Cosa lo rende diverso

| | Gli altri | Vigimail |
| --- | --- | --- |
| Gmail, Gemini e altri assistenti | rispondono su uno schermo, quando li apri | risponde nella stanza, parla per primo al mattino e agisce sulla casa |
| L'[integrazione IMAP](https://www.home-assistant.io/integrations/imap) | ti dà il testo di ogni email. Tu scrivi un template per ogni impaginazione | capisce la tua domanda o la tua frase, con qualsiasi impaginazione |
| [Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages) | segue i pacchi dei corrieri che conosce | legge qualsiasi mittente, su qualsiasi argomento. Stanno bene insieme |
| Un'integrazione per ogni negozio o fornitore | esiste solo per alcuni e si rompe quando cambia il loro sito | funziona con tutti quelli che mandano email |

<!-- ha-marketplace:exclude-start -->
## Installare

Serve Home Assistant 2026.8 o successivo.

[![Apri Vigimail nel Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Apri il Marketplace (HACS prima di Home Assistant 2026.11), poi ⋮ > **Repository personalizzate**.
2. Aggiungi `https://github.com/iskanderjaiem/vigimail` come **Integrazione** e scarica Vigimail.
3. Vai in **Impostazioni > Dispositivi e servizi > Aggiungi integrazione** e scegli **Vigimail**.

<details>
<summary>Senza il Marketplace</summary>

Copia la cartella `custom_components/vigimail` nella cartella `custom_components` della tua configurazione, riavvia Home Assistant, poi fai il passo 3.
</details>
<!-- ha-marketplace:exclude-end -->

## Configurare

1. **La tua casella.** Scrivi il tuo indirizzo. Vigimail trova il server di posta e ti dice dove ottenere la password. Gmail, iCloud e Yahoo vogliono una *password per le app*: si crea in un minuto e si può revocare quando vuoi.
2. **Cosa può fare.** Leggere tutte le tue email tranne la pubblicità, per conoscere la tua giornata, o solo quelle che indichi. Rispondere a voce, o solo nella sua pagina.
3. **Un'IA.** Vigimail usa una di quelle che il tuo Home Assistant ha già: [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) con una chiave gratuita, [OpenAI](https://www.home-assistant.io/integrations/openai_conversation), [Claude](https://www.home-assistant.io/integrations/anthropic), [Ollama](https://www.home-assistant.io/integrations/ollama) o [llama.cpp](https://www.home-assistant.io/integrations/llama_cpp) sul tuo computer, o qualsiasi altra che offra le [attività di IA](https://www.home-assistant.io/integrations/ai_task). Senza IA, Vigimail sa comunque accorgersi di un'email che non arriva.
4. **È tutto.** Apri **Vigimail** nel menu: pochi minuti dopo, la tua giornata è lì.

## Ovunque in Home Assistant

La pagina è solo l'inizio. Vigimail aggiunge anche:

- un **calendario** con tutto ciò che le tue email prevedono, e sensori per ciò che ti aspetta e per le novità del giorno, pronti per le tue plance;
- un **dispositivo per ogni sorveglianza**, con il suo calendario, l'importo o il totale con i valori passati, e un evento quando qualcosa è previsto, cambia, viene annullato o manca;
- un **avviso** sui tuoi telefoni, quando ne vuoi uno;
- due **azioni**, `vigimail.ask` e `vigimail.news`, per i tuoi script.

[Le ricette](docs/automations.md) (in inglese) mostrano cosa farne, e [un blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) si occupa del prima, del durante e del dopo di un evento.

## Poche richieste all'IA, di proposito

Cercare nuove email non usa l'IA: Vigimail lo fa da solo, appena il server di posta ne annuncia una, e ogni 15 minuti.

Se gli lasci leggere tutte le tue email, mette da parte la pubblicità, legge le altre una volta sola, fino a otto insieme, e di ognuna conserva solo una breve nota. Le novità del giorno vogliono una richiesta in più, una domanda una o due.

Le sorveglianze sono ancora più leggere. Dopo due bollette dello stesso mittente, Vigimail ricorda dove è scritto l'importo e legge le successive da solo. L'IA torna per confermare un cambiamento prima di avvisarti e per controllare un'email su dieci.

Un limite giornaliero, 60 richieste se non lo cambi, ti evita sorprese. Non blocca mai le tue domande.

## Le tue email restano tue

- **Sola lettura.** Vigimail non può inviare, spostare o eliminare un'email, e non la segna nemmeno come letta.
- **Nessun server nostro.** La tua password e le brevi note che Vigimail conserva per 45 giorni restano nel tuo Home Assistant.
- **Cosa vede l'IA.** Se accetti, il testo delle tue email tranne la pubblicità, senza link e con i numeri di conto e di carta nascosti. Altrimenti solo le email che corrispondono a una sorveglianza e, quando ne crei una, un elenco di mittenti e oggetti fra cui scegliere.
- **Niente codici di accesso.** Le email che portano un codice monouso restano da parte: non arrivano né all'IA né al tuo altoparlante.
- **Chi può chiedere.** La pagina è per gli amministratori del tuo Home Assistant. Chiunque in casa può chiedere a voce, a meno che tu non lo disattivi.
- **L'IA la scegli tu.** Con una locale, niente esce di casa. Quelle online hanno le loro regole. Google, per esempio, [può usare ciò che invii](https://ai.google.dev/gemini-api/terms) con una chiave gratuita e chiede di non inviare informazioni personali, tranne nello Spazio economico europeo, in Svizzera e nel Regno Unito, dove le chiavi gratuite seguono le regole di quelle a pagamento.

## Caselle di posta

| Casella | Accesso |
| --- | --- |
| Gmail, Google Workspace, iCloud, Yahoo, AOL | con una password per le app |
| Libero, altri provider, il tuo dominio | il server viene trovato da solo, oppure lo scrivi tu |
| Proton Mail | con [Proton Mail Bridge](https://proton.me/mail/bridge) in casa |
| Outlook.com, Hotmail, Microsoft 365 | non direttamente: Microsoft non accetta più le password. Inoltra le email da seguire a un'altra casella |
| Tuta | no, non ha accesso IMAP |

## Domande

### Funziona con Gmail?

Sì, con una password per le app. Non c'è nessun progetto Google Cloud da creare. Vigimail vede anche le email che un filtro tiene fuori dalla posta in arrivo.

### È gratis?

Sì, e open source. Un'IA locale non costa nulla. Nemmeno una chiave gratuita di Google Gemini: quando il suo limite giornaliero è raggiunto, le tue email aspettano.

### Quale assistente vocale serve?

Nessuno per la pagina. Per chiedere a voce, qualsiasi [assistente di Home Assistant](https://www.home-assistant.io/voice_control/), sul telefono o su un dispositivo vocale. Quello di base conosce le domande più comuni in sei lingue. Uno che usa un'IA le capisce tutte.

### Quanto è veloce?

Una domanda richiede pochi secondi. Con Gmail e la maggior parte delle caselle, una sorveglianza legge un'email pochi secondi dopo l'arrivo. Altrimenti, entro 15 minuti.

### Un'email può ingannare la mia casa?

Chiunque può scriverti, quindi Vigimail è prudente. Un'email con un mittente falso viene lasciata da parte quando il tuo fornitore di posta se ne accorge. Un'ora o un importo che non c'è nell'email viene rifiutato, come una data che la contraddice. Solo il mittente di una data può spostarla. L'IA non ha strumenti e risponde solo a domande, e i link non arrivano mai nei tuoi avvisi.

Un'IA può comunque sbagliare, e chiunque può scriverti. Per questo la pagina non propone serrature, cancelli o allarmi.

### E senza Home Assistant?

Un'[edizione per Google Sheets](google-sheets/README.md), più piccola, controlla una casella Gmail una volta al giorno. Serve solo un account Google (istruzioni in inglese).

## Aiuto

- Qualcosa non funziona? [Diccelo](https://github.com/iskanderjaiem/vigimail/issues/new/choose), con il file di diagnostica (Vigimail > ⋮ > *Scarica la diagnostica*). Non contiene email, nomi o importi.
- Vuoi aiutare? Leggi [CONTRIBUTING.md](CONTRIBUTING.md) (in inglese). Una casella e un'IA dimostrative permettono di provare tutto senza usare le tue.
- La tua casa ora legge le tue email? Una stella su [GitHub](https://github.com/iskanderjaiem/vigimail) aiuta altri a trovare Vigimail.

[Licenza MIT](LICENSE). Vigimail non è affiliato a Home Assistant, a Google o ad alcun fornitore di posta.
