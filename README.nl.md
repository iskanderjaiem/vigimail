<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Vraag je huis wat er in je e-mails staat
</h1>

<p align="center"><b>Het antwoordt hardop, vat 's ochtends je dag samen en doet iets wanneer een e-mail dat zegt.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Versie"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 of nieuwer">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iskanderjaiem/vigimail" alt="MIT-licentie"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · Nederlands</p>
<!-- ha-marketplace:exclude-end -->

*Wanneer komt mijn pakket? Wat moet ik nog betalen? Hoe laat vertrekt mijn trein maandag?* Je e-mails weten het. Nu kan je huis het je vertellen.

**Vigimail is een integratie voor [Home Assistant](https://www.home-assistant.io) die je mailbox leest met de AI die je zelf kiest.** Stel een vraag, hoor je dag bij het ontbijt of koppel een e-mail aan een scène. Alles gebeurt op één pagina in het menu, zonder een regel YAML.

Het werkt met Gmail, iCloud, Yahoo, Proton Mail en de meeste mailboxen met IMAP. De AI kies je zelf: Google Gemini, OpenAI, Claude of een lokaal model met Ollama.

<div align="center">

![Een vraag over een pakket krijgt antwoord. Daarna koppelt één zin de volgende pakketten aan een script, 10 minuten voordat ze komen](docs/images/ask.gif)

</div>

## Vragen, luisteren, doen

**Vragen.** Typ een vraag op de Vigimail-pagina of stel hem aan de [spraakassistent](https://www.home-assistant.io/voice_control/) van je huis, op een spraakapparaat of op je telefoon. Je krijgt de dag, het tijdstip of het bedrag. Als je e-mails het niet vertellen, zegt Vigimail dat ook.

**Luisteren.** Elke ochtend kan een luidspreker je dag in een paar zinnen samenvatten: bezorgingen, afspraken, wie op antwoord wacht, wat er nog te betalen is. Jij kiest het tijdstip en de kamer. Hij kan wachten tot er iemand binnenkomt en zwijgt als er niets belangrijks is.

**Doen.** Schrijf *Als er een pakket gepland is, start dan 10 minuten vooraf de scène Bezorging*. Vigimail vindt deze e-mails, laat zien wat het begrepen heeft en maakt een gewone automatisering die je kunt openen en wijzigen. Verschuift een latere e-mail de bezorging, dan schuift je huis mee.

![De Vigimail-pagina: het antwoord op een vraag, het nieuws van de dag, wat op je wacht en wat eraan komt](docs/images/page.png)

## 10 ideeën om te beginnen

| | Je vraagt of schrijft | Je huis |
| ---: | --- | --- |
| 1 | *Wanneer komt mijn pakket?* | noemt de dag en het tijdvak, van welke winkel of bezorger ook |
| 2 | *Hoe ziet mijn dag eruit?* | vertelt over bezorgingen, afspraken en wat haast heeft. Elke ochtend vanzelf, als je wilt |
| 3 | *Wat moet ik nog betalen?* | somt de openstaande rekeningen op, met het bedrag en de laatste dag |
| 4 | *Wie wacht op mijn antwoord?* | noemt de mensen, niet de nieuwsbrieven |
| 5 | *Hoe laat vertrekt mijn trein maandag?* | vindt het ticket, ook als je het twee maanden geleden kocht. Vraag ook naar het boekingsnummer |
| 6 | *Als er een pakket gepland is, start dan 10 minuten vooraf de scène Bezorging* | doet dat bij elk pakket, ook als het tijdvak verschuift |
| 7 | *Als mijn internetrekening boven € 40 komt, doe dan de bureaulamp aan* | volgt elk bedrag dat terugkomt in je e-mails: een prijs, een tarief, een saldo |
| 8 | *Waarschuw me als het nachtelijke back-uprapport niet komt* | merkt de e-mail op die ontbreekt |
| 9 | *Zet mijn diensten in de agenda* | houdt die bij, voor je wandtablet en je wekker |
| 10 | *Als er een stroomonderbreking wordt aangekondigd, laad dan de avond ervoor de batterij op* | maakt zich klaar terwijl jij aan iets anders denkt |

De vragen 1 tot en met 5 werken ook hardop. Gebruik je eigen woorden, in je eigen taal. Wie er ook schrijft en hoe de e-mail er ook uitziet, de AI vindt de dagen, de tijdstippen en de bedragen, en Vigimail controleert ze in de e-mail.

## Wat het anders maakt

| | De anderen | Vigimail |
| --- | --- | --- |
| Gmail, Gemini en andere assistenten | antwoorden op een scherm, als je ze opent | antwoordt in de kamer, begint 's ochtends zelf en doet iets in je huis |
| De [IMAP-integratie](https://www.home-assistant.io/integrations/imap) | geeft je de tekst van elke e-mail. Jij schrijft een template voor elke opmaak | begrijpt je vraag of je zin, bij elke opmaak |
| [Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages) | volgt de pakketten van de bezorgers die het kent | leest elke afzender, over elk onderwerp. Ze gaan goed samen |
| Een integratie per winkel of leverancier | bestaat voor een paar ervan en gaat stuk als hun website verandert | werkt met iedereen die e-mails stuurt |

<!-- ha-marketplace:exclude-start -->
## Installeren

Je hebt Home Assistant 2026.8 of nieuwer nodig.

[![Vigimail openen in de Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Open de Marketplace (HACS vóór Home Assistant 2026.11), dan ⋮ > **Aangepaste repositories**.
2. Voeg `https://github.com/iskanderjaiem/vigimail` toe als **Integratie** en download Vigimail.
3. Ga naar **Instellingen > Apparaten en diensten > Integratie toevoegen** en kies **Vigimail**.

<details>
<summary>Zonder de Marketplace</summary>

Kopieer de map `custom_components/vigimail` naar de map `custom_components` van je configuratie, herstart Home Assistant en ga verder met stap 3.
</details>
<!-- ha-marketplace:exclude-end -->

## Instellen

1. **Je mailbox.** Vul je adres in. Vigimail vindt de mailserver en vertelt je waar je het wachtwoord krijgt. Gmail, iCloud en Yahoo willen een *app-wachtwoord*: dat maak je in een minuut en je kunt het altijd intrekken.
2. **Wat het mag.** Al je e-mails lezen behalve reclame, zodat het je dag kent, of alleen de e-mails die je noemt. Hardop antwoorden, of alleen op zijn pagina.
3. **Een AI.** Vigimail gebruikt er een die je Home Assistant al heeft: [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) met een gratis sleutel, [OpenAI](https://www.home-assistant.io/integrations/openai_conversation), [Claude](https://www.home-assistant.io/integrations/anthropic), [Ollama](https://www.home-assistant.io/integrations/ollama) of [llama.cpp](https://www.home-assistant.io/integrations/llama_cpp) op je eigen computer, of een andere die [AI-taken](https://www.home-assistant.io/integrations/ai_task) aanbiedt. Ook zonder AI merkt Vigimail dat een e-mail uitblijft.
4. **Dat is alles.** Open **Vigimail** in het menu: een paar minuten later staat je dag er.

## Overal in Home Assistant

De pagina is nog maar het begin. Vigimail voegt ook toe:

- een **agenda** met alles wat je e-mails aankondigen, en sensoren voor wat op je wacht en voor het nieuws van de dag, klaar voor je dashboards;
- een **apparaat voor elke bewaking**, met een eigen agenda, het bedrag of het totaal met de eerdere waarden, en een gebeurtenis als er iets gepland, veranderd of afgezegd wordt of ontbreekt;
- een **melding** op je telefoons, als je er een wilt;
- twee **acties**, `vigimail.ask` en `vigimail.news`, voor je eigen scripts.

[De recepten](docs/automations.md) (in het Engels) laten zien wat je ermee kunt doen, en [een blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) regelt het voor, het tijdens en het na van een gebeurtenis.

## Weinig AI-verzoeken, met opzet

Nieuwe e-mails zoeken gebruikt geen AI: Vigimail doet het zelf, zodra je mailserver er een aankondigt, en elke 15 minuten.

Als je het al je e-mails laat lezen, laat het de reclame weg, leest het de andere één keer, tot acht tegelijk, en bewaart het van elk alleen een korte notitie. Het nieuws van de dag kost één verzoek extra, een vraag een of twee.

Bewakingen zijn nog zuiniger. Na twee rekeningen van dezelfde afzender onthoudt Vigimail waar het bedrag staat en leest het de volgende zelf. De AI komt terug om een verandering te bevestigen voordat je een melding krijgt, en om één op de tien e-mails te controleren.

Een daglimiet, standaard 60 verzoeken, behoedt je voor verrassingen. Je vragen blokkeert het nooit.

## Je e-mails blijven van jou

- **Alleen lezen.** Vigimail kan geen e-mail versturen, verplaatsen of verwijderen en markeert hem niet eens als gelezen.
- **Geen server van ons.** Je wachtwoord en de korte notities die Vigimail 45 dagen bewaart, blijven in je Home Assistant.
- **Wat de AI ziet.** Als je dat goedvindt, de tekst van je e-mails behalve reclame, zonder links en met verborgen rekening- en kaartnummers. Anders alleen de e-mails die bij een bewaking horen en, als je er een maakt, een lijst met afzenders en onderwerpen om uit te kiezen.
- **Geen inlogcodes.** E-mails met een eenmalige code blijven buiten beschouwing: de AI en je speaker krijgen ze niet.
- **Wie kan vragen.** De pagina is voor de beheerders van je Home Assistant. Iedereen in huis kan hardop vragen, tenzij je dat uitzet.
- **De AI kies je zelf.** Met een lokale AI verlaat niets je huis. Online AI's hebben hun eigen regels. Google bijvoorbeeld [mag gebruiken wat je stuurt](https://ai.google.dev/gemini-api/terms) met een gratis sleutel en vraagt om geen persoonlijke gegevens te sturen, behalve in de Europese Economische Ruimte, Zwitserland en het Verenigd Koninkrijk, waar voor gratis sleutels de regels van betaalde gelden.

## Mailboxen

| Mailbox | Toegang |
| --- | --- |
| Gmail, Google Workspace, iCloud, Yahoo, AOL | met een app-wachtwoord |
| Internetproviders, je eigen domein | de server wordt gevonden, of je vult hem in |
| Proton Mail | met [Proton Mail Bridge](https://proton.me/mail/bridge) bij jou thuis |
| Outlook.com, Hotmail, Microsoft 365 | niet rechtstreeks: Microsoft accepteert geen wachtwoorden meer. Stuur de e-mails die je wilt volgen door naar een andere mailbox |
| Tuta | nee, er is geen IMAP-toegang |

## Vragen

### Werkt het met Gmail?

Ja, met een app-wachtwoord. Je hoeft geen Google Cloud-project te maken. Vigimail ziet ook de e-mails die een filter buiten de inbox houdt.

### Is het gratis?

Ja, en open source. Een lokale AI kost niets. Een gratis sleutel van Google Gemini ook niet: als de daglimiet is bereikt, wachten je e-mails.

### Welke spraakassistent heb ik nodig?

Geen voor de pagina. Om hardop te vragen, volstaat elke [assistent van Home Assistant](https://www.home-assistant.io/voice_control/), op je telefoon of op een spraakapparaat. De eenvoudige kent de gebruikelijke vragen in zes talen. Een met AI begrijpt ze allemaal.

### Hoe snel is het?

Een vraag duurt een paar seconden. Met Gmail en de meeste mailboxen leest een bewaking een e-mail een paar seconden na aankomst. Anders binnen 15 minuten.

### Kan een e-mail mijn huis misleiden?

Iedereen kan je schrijven, dus Vigimail is voorzichtig. Een e-mail met een valse afzender wordt overgeslagen als je mailprovider die herkent. Een uur of een bedrag dat niet in de e-mail staat wordt geweigerd, net als een datum die de e-mail tegenspreekt. Alleen de afzender van een datum kan die verzetten. De AI heeft geen gereedschap en beantwoordt alleen vragen, en links komen nooit in je meldingen.

Een AI kan zich toch vergissen, en iedereen kan je schrijven. Daarom biedt de pagina geen slot, geen poort en geen alarm aan.

### En zonder Home Assistant?

Een kleinere [editie voor Google Sheets](google-sheets/README.md) kijkt één keer per dag in een Gmail-mailbox. Je hebt er alleen een Google-account voor nodig (uitleg in het Engels).

## Hulp

- Werkt er iets niet? [Laat het ons weten](https://github.com/iskanderjaiem/vigimail/issues/new/choose), met het diagnosebestand (Vigimail > ⋮ > *Diagnostiek downloaden*). Er staat geen e-mail, naam of bedrag in.
- Wil je helpen? Lees [CONTRIBUTING.md](CONTRIBUTING.md) (in het Engels). Met een demomailbox en een demo-AI kun je alles proberen zonder je eigen te gebruiken.
- Leest je huis nu je e-mails? Een ster op [GitHub](https://github.com/iskanderjaiem/vigimail) helpt anderen om Vigimail te vinden.

[MIT-licentie](LICENSE). Vigimail is niet verbonden aan Home Assistant, Google of een mailprovider.
