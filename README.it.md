<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Chiedi alla tua casa cosa dicono le tue email
</h1>

<p align="center"><b>Risponde a voce, e i tuoi dispositivi agiscono quando un'email lo dice.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Test"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Versione"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 o successivo">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E6F78" alt="Licenza MIT"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · Italiano · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

**Vigimail è un'integrazione per [Home Assistant](https://www.home-assistant.io) che legge la tua casella con l'IA che scegli tu:** Google Gemini, OpenAI, Claude o una locale con Ollama. Funziona con Gmail, iCloud, Yahoo, Proton Mail e la maggior parte delle caselle con IMAP. Tutto è in una pagina del menu, senza YAML.

<div align="center">

![Una domanda su un pacco riceve la sua risposta. Poi basta una frase perché l'altoparlante della cucina annunci i pacchi consegnati](docs/images/ask.gif)

</div>

## Arriva un'email, la tua casa agisce

| L'email | La tua casa |
| --- | --- |
| 📦 Il tuo pacco è stato consegnato | lo dice in cucina |
| 🏬 Il tuo pacco ti aspetta al punto di ritiro | te lo ricorda quando apri la porta di casa |
| 🎥 La tua videochiamata è alle 14 | mette la lampada dello studio in rosso e il robot aspirapolvere in pausa fino alla fine della chiamata |
| 🏫 Un messaggio della scuola, del capo o di un cliente | accende la lampada di allerta finché non l'hai letto |
| 🧾 La tua bolletta di internet, più alta del mese scorso | mette la lampada di allerta in rosso finché non l'hai vista |
| 📷 La tua telecamera è offline | riavvia la sua presa smart |

Basta una frase: *Durante le mie videochiamate, metti la lampada dello studio in rosso.* Vigimail trova queste email, mostra cosa ha capito e crea una normale automazione che puoi aprire e modificare. Comanda luci, prese, altoparlanti, riscaldamento, tapparelle, robot, scene e script.

## Chiedere, o solo ascoltare

*Quando arriva il mio pacco? Cosa mi resta da pagare? A che ora parte il mio treno lunedì?* Chiedi nella pagina, o a voce con l'[assistente vocale](https://www.home-assistant.io/voice_control/) di casa. Se le tue email non lo dicono, Vigimail te lo dice.

Ogni mattina un altoparlante può anche riassumere la tua giornata: consegne, appuntamenti, bollette, chi aspetta una risposta. Tace quando non c'è nulla di importante.

![La pagina di Vigimail: la risposta a una domanda, le novità del giorno, ciò che ti aspetta e ciò che è in arrivo](docs/images/page.png)

## Cosa lo rende diverso

- **Gemini, ChatGPT e gli altri** rispondono su uno schermo, quando chiedi. Vigimail parla nella stanza e agisce sulla casa.
- **L'[integrazione IMAP](https://www.home-assistant.io/integrations/imap)** ti dà il testo grezzo, e scrivi un modello per ogni mittente. Qui una frase vale per tutti.
- **[Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages)** segue i pacchi dei corrieri che conosce. Vigimail legge qualsiasi mittente, per qualsiasi cosa. Stanno bene insieme.

<!-- ha-marketplace:exclude-start -->
## Installare

Serve Home Assistant 2026.8 o successivo.

[![Apri Vigimail nel Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Premi il pulsante qui sopra, oppure apri il Marketplace, scegli **Aggiungi dal collegamento** e incolla `https://github.com/iskanderjaiem/vigimail`. Installa Vigimail, poi riavvia Home Assistant. (Prima di Home Assistant 2026.11 il Marketplace si chiama HACS: ⋮ > **Repository personalizzate**, tipo **Integrazione**.)
2. Vai in **Impostazioni > Dispositivi e servizi > Aggiungi integrazione** e scegli **Vigimail**.
3. Scrivi il tuo indirizzo. Vigimail trova il server di posta e ti dice dove ottenere una *password per le app* se la tua casella la chiede, come Gmail, iCloud e Yahoo.
4. Scegli cosa può leggere: tutte le tue email tranne la pubblicità, o solo quelle che indichi.
5. Apri **Vigimail** nel menu. Se Home Assistant non ha ancora un'IA, la pagina ti aiuta ad aggiungerne una.

<details>
<summary>Senza il Marketplace</summary>

Copia la cartella `custom_components/vigimail` nella cartella `custom_components` della tua configurazione, riavvia Home Assistant, poi continua dal passo 2.
</details>
<!-- ha-marketplace:exclude-end -->

## Le tue email restano tue

- **Sola lettura.** Vigimail non può inviare, spostare o eliminare un'email, né segnarla come letta.
- **Nessun server nostro.** La tua password e poche brevi note restano nel tuo Home Assistant.
- **L'IA la scegli tu.** Con una locale, niente esce di casa. Una online riceve il testo delle email, senza link e numeri di conto. Le email con un codice di accesso vengono messe da parte. Google [può usare ciò che invii](https://ai.google.dev/gemini-api/terms) con una chiave gratuita, tranne nello Spazio economico europeo, in Svizzera e nel Regno Unito.
- **Nessuno gioca con la tua casa.** I mittenti falsi vengono scartati, e così le ore e gli importi che non sono nell'email. Serrature, cancelli e allarmi non sono nella lista.

## Buono a sapersi

- **Gratis e open source.** Basta una chiave gratuita di [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation): una richiesta legge fino a otto email, e Vigimail distribuisce le sue richieste nell'arco della giornata, entro un limite che scegli tu.
- **Veloce.** Con Gmail e la maggior parte delle caselle, la casa reagisce pochi secondi dopo l'email. Altrimenti, entro 15 minuti.
- **Altre caselle.** Proton Mail richiede il suo [Bridge](https://proton.me/mail/bridge) in casa. Outlook.com, Hotmail e Microsoft 365 non accettano più password: inoltra le email a un'altra casella.
- **Di più per le tue automazioni.** Calendari, sensori, eventi, azioni e blueprint: [guarda le ricette](docs/automations.md) (in inglese).
- **Niente Home Assistant?** Un'[edizione per Google Sheets](google-sheets/README.md), più piccola, controlla Gmail una volta al giorno (istruzioni in inglese).

## Aiuto

Qualcosa non funziona, o hai un'idea? [Diccelo](https://github.com/iskanderjaiem/vigimail/issues/new/choose). Il file di diagnostica non contiene email, nomi o importi. Per partecipare, leggi [CONTRIBUTING.md](CONTRIBUTING.md) (in inglese): una casella e un'IA dimostrative permettono di provare tutto senza usare le tue.

Se Vigimail ti è utile, una stella su [GitHub](https://github.com/iskanderjaiem/vigimail) aiuta altri a trovarlo.

[Licenza MIT](LICENSE). Vigimail non è affiliato a Home Assistant, a Google o ad alcun fornitore di posta.
