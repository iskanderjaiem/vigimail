<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Vraag je huis wat er in je e-mails staat
</h1>

<p align="center"><b>Het antwoordt hardop, en je apparaten doen iets wanneer een e-mail dat zegt.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Versie"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 of nieuwer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E6F78" alt="MIT-licentie"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · Nederlands</p>
<!-- ha-marketplace:exclude-end -->

**Vigimail is een integratie voor [Home Assistant](https://www.home-assistant.io) die je mailbox leest met de AI die je zelf kiest:** Google Gemini, OpenAI, Claude of een lokale met Ollama. Het werkt met Gmail, iCloud, Yahoo, Proton Mail en de meeste mailboxen met IMAP. Alles staat op één pagina in het menu, zonder YAML.

<div align="center">

![Een vraag over een pakket krijgt antwoord. Daarna is één zin genoeg om bezorgde pakketten te laten aankondigen op de luidspreker in de keuken](docs/images/ask.gif)

</div>

## Er komt een e-mail, je huis doet iets

| De e-mail | Je huis |
| --- | --- |
| 📦 Je pakket is bezorgd | zegt het in de keuken |
| 🏬 Je pakket ligt klaar bij het afhaalpunt | herinnert je eraan als je de voordeur opent |
| 🎥 Je videogesprek is om 14.00 uur | zet de bureaulamp op rood en pauzeert de robotstofzuiger tot het gesprek voorbij is |
| 🏫 Een bericht van school, je baas of een klant | doet de waarschuwingslamp aan tot je het hebt gelezen |
| 🧾 Je internetrekening, hoger dan vorige maand | zet de waarschuwingslamp op rood tot je het hebt gezien |
| 📷 Je camera is offline | herstart de slimme stekker |

Eén zin is genoeg: *Zet tijdens mijn videogesprekken de bureaulamp op rood.* Vigimail vindt deze e-mails, laat zien wat het begrepen heeft en maakt een gewone automatisering die je kunt openen en wijzigen. Het bedient je lampen, stekkers, luidsprekers, verwarming, rolluiken, robots, scènes en scripts.

## Vragen, of gewoon luisteren

*Wanneer komt mijn pakket? Wat moet ik nog betalen? Hoe laat vertrekt mijn trein maandag?* Vraag het op de pagina, of hardop aan de [spraakassistent](https://www.home-assistant.io/voice_control/) van je huis. Als je e-mails het niet vertellen, zegt Vigimail dat ook.

Elke ochtend kan een luidspreker ook je dag samenvatten: bezorgingen, afspraken, rekeningen, wie op antwoord wacht. Hij zwijgt als er niets belangrijks is.

![De Vigimail-pagina: het antwoord op een vraag, het nieuws van de dag, wat op je wacht en wat eraan komt](docs/images/page.png)

## Wat het anders maakt

- **Gemini, ChatGPT en de andere** antwoorden op een scherm, als je iets vraagt. Vigimail spreekt in de kamer en bedient je huis.
- **De [IMAP-integratie](https://www.home-assistant.io/integrations/imap)** geeft je ruwe tekst, en je schrijft een sjabloon voor elke afzender. Hier geldt één zin voor allemaal.
- **[Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages)** volgt de pakketten van de bezorgers die het kent. Vigimail leest elke afzender, over alles. Ze gaan goed samen.

<!-- ha-marketplace:exclude-start -->
## Installeren

Je hebt Home Assistant 2026.8 of nieuwer nodig.

[![Vigimail openen in de Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Druk op de knop hierboven, of open de Marketplace, kies **Via link toevoegen** en plak `https://github.com/iskanderjaiem/vigimail`. Installeer Vigimail en herstart Home Assistant. (Vóór Home Assistant 2026.11 heet de Marketplace HACS: ⋮ > **Aangepaste repositories**, type **Integratie**.)
2. Ga naar **Instellingen > Apparaten en diensten > Integratie toevoegen** en kies **Vigimail**.
3. Typ je adres. Vigimail vindt de mailserver en vertelt je waar je een *app-wachtwoord* krijgt als je mailbox daarom vraagt, zoals Gmail, iCloud en Yahoo.
4. Kies wat het mag lezen: al je e-mails behalve reclame, of alleen die je noemt.
5. Open **Vigimail** in het menu. Heeft Home Assistant nog geen AI, dan helpt de pagina je er een toe te voegen.

<details>
<summary>Zonder de Marketplace</summary>

Kopieer de map `custom_components/vigimail` naar de map `custom_components` van je configuratie, herstart Home Assistant en ga verder met stap 2.
</details>
<!-- ha-marketplace:exclude-end -->

## Je e-mails blijven van jou

- **Alleen lezen.** Vigimail kan geen e-mail versturen, verplaatsen of verwijderen, en ook niet als gelezen markeren.
- **Geen server van ons.** Je wachtwoord en een paar korte notities blijven in je Home Assistant.
- **De AI kies je zelf.** Met een lokale AI verlaat niets je huis. Een online AI krijgt de tekst van de e-mails, zonder links en rekeningnummers. E-mails met een inlogcode blijven buiten beschouwing. Google [mag gebruiken wat je stuurt](https://ai.google.dev/gemini-api/terms) met een gratis sleutel, behalve in de Europese Economische Ruimte, Zwitserland en het Verenigd Koninkrijk.
- **Niemand speelt met je huis.** Valse afzenders worden eruit gehaald, net als tijden en bedragen die niet in de e-mail staan. Sloten, poorten en alarmen staan niet in de lijst.

## Goed om te weten

- **Gratis en open source.** Een gratis sleutel van [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) is genoeg: één verzoek leest tot acht e-mails, en Vigimail spreidt zijn verzoeken over de dag, binnen een limiet die je zelf kiest.
- **Snel.** Met Gmail en de meeste mailboxen reageert je huis een paar seconden na de e-mail. Anders binnen 15 minuten.
- **Andere mailboxen.** Proton Mail heeft zijn [Bridge](https://proton.me/mail/bridge) bij je thuis nodig. Outlook.com, Hotmail en Microsoft 365 accepteren geen wachtwoorden meer: stuur de e-mails door naar een andere mailbox.
- **Meer voor je automatiseringen.** Agenda's, sensoren, gebeurtenissen, acties en blueprints: [bekijk de recepten](docs/automations.md) (in het Engels).
- **Geen Home Assistant?** Een kleinere [editie voor Google Sheets](google-sheets/README.md) kijkt één keer per dag in Gmail (uitleg in het Engels).

## Hulp

Werkt er iets niet, of heb je een idee? [Laat het ons weten](https://github.com/iskanderjaiem/vigimail/issues/new/choose). In het diagnosebestand staat geen e-mail, naam of bedrag. Meedoen? Lees [CONTRIBUTING.md](CONTRIBUTING.md) (in het Engels): met een demomailbox en een demo-AI kun je alles proberen zonder je eigen te gebruiken.

Heb je iets aan Vigimail? Een ster op [GitHub](https://github.com/iskanderjaiem/vigimail) helpt anderen om het te vinden.

[MIT-licentie](LICENSE). Vigimail is niet verbonden aan Home Assistant, Google of een mailprovider.
