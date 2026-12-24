<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Frag dein Zuhause nach deinen E-Mails
</h1>

<p align="center"><b>Es antwortet laut, und deine Geräte handeln, wenn eine E-Mail es sagt.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Version"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 oder neuer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E6F78" alt="MIT-Lizenz"></a>
</p>

<p align="center"><a href="README.md">English</a> · Deutsch · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

**Vigimail ist eine Integration für [Home Assistant](https://www.home-assistant.io), die dein Postfach mit der KI deiner Wahl liest:** Google Gemini, OpenAI, Claude oder eine lokale mit Ollama. Es funktioniert mit Gmail, iCloud, Yahoo, Proton Mail und den meisten Postfächern mit IMAP. Alles ist auf einer Seite im Menü, ohne YAML.

<div align="center">

![Eine Frage zu einem Paket bekommt ihre Antwort. Dann genügt ein Satz, damit der Lautsprecher in der Küche zugestellte Pakete ansagt](docs/images/ask.gif)

</div>

## Eine E-Mail kommt, dein Zuhause handelt

| Die E-Mail | Dein Zuhause |
| --- | --- |
| 📦 Dein Paket wurde zugestellt | sagt es in der Küche |
| 🏬 Dein Paket wartet im Paketshop | erinnert dich, wenn du die Haustür öffnest |
| 🎥 Dein Videoanruf ist um 14 Uhr | schaltet die Bürolampe rot und hält den Saugroboter an, bis der Anruf vorbei ist |
| 🏫 Eine Nachricht von der Schule, vom Chef oder von einem Kunden | schaltet die Warnlampe ein, bis du sie gelesen hast |
| 🧾 Deine Internetrechnung, höher als letzten Monat | schaltet die Warnlampe rot, bis du es gesehen hast |
| 📷 Deine Kamera ist offline | startet ihre smarte Steckdose neu |

Ein Satz genügt: *Schalte während meiner Videoanrufe die Bürolampe rot.* Vigimail findet diese E-Mails, zeigt, was es verstanden hat, und legt eine gewöhnliche Automatisierung an, die du öffnen und ändern kannst. Es steuert deine Lichter, Steckdosen, Lautsprecher, Heizung, Rollläden, Roboter, Szenen und Skripte.

## Fragen oder einfach zuhören

*Wann kommt mein Paket? Was muss ich noch bezahlen? Um wie viel Uhr geht mein Zug am Montag?* Frag auf der Seite oder laut über den [Sprachassistenten](https://www.home-assistant.io/voice_control/) deines Zuhauses. Wenn deine E-Mails es nicht verraten, sagt Vigimail das auch.

Jeden Morgen kann ein Lautsprecher auch deinen Tag zusammenfassen: Lieferungen, Termine, Rechnungen, wer auf eine Antwort wartet. Er bleibt still, wenn nichts wichtig ist.

![Die Vigimail-Seite: die Antwort auf eine Frage, das Neueste vom Tag, was auf dich wartet und was ansteht](docs/images/page.png)

## Was anders ist

- **Gemini, ChatGPT und die anderen** antworten auf einem Bildschirm, wenn du fragst. Vigimail spricht im Raum und steuert dein Zuhause.
- **Die [IMAP-Integration](https://www.home-assistant.io/integrations/imap)** gibt dir rohen Text, und du schreibst für jeden Absender eine Vorlage. Hier gilt ein Satz für alle.
- **[Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages)** verfolgt die Pakete der Paketdienste, die es kennt. Vigimail liest jeden Absender, zu jedem Thema. Beide ergänzen sich gut.

<!-- ha-marketplace:exclude-start -->
## Installieren

Du brauchst Home Assistant 2026.8 oder neuer.

[![Vigimail im Marketplace öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Drücke die Schaltfläche oben, oder öffne den Marketplace, wähle **Über Link hinzufügen** und füge `https://github.com/iskanderjaiem/vigimail` ein. Installiere Vigimail und starte Home Assistant neu. (Vor Home Assistant 2026.11 heißt der Marketplace HACS: ⋮ > **Benutzerdefinierte Repositorys**, Typ **Integration**.)
2. Gehe zu **Einstellungen > Geräte & Dienste > Integration hinzufügen** und wähle **Vigimail**.
3. Gib deine Adresse ein. Vigimail findet den Mailserver und sagt dir, wo du ein *App-Passwort* bekommst, falls dein Postfach eines verlangt, wie Gmail, iCloud und Yahoo.
4. Wähle, was es lesen darf: alle deine E-Mails außer Werbung oder nur die, die du nennst.
5. Öffne **Vigimail** im Menü. Hat Home Assistant noch keine KI, hilft dir die Seite, eine hinzuzufügen.

<details>
<summary>Ohne den Marketplace</summary>

Kopiere den Ordner `custom_components/vigimail` in den Ordner `custom_components` deiner Konfiguration, starte Home Assistant neu und mache mit Schritt 2 weiter.
</details>
<!-- ha-marketplace:exclude-end -->

## Deine E-Mails bleiben deine

- **Nur lesen.** Vigimail kann keine E-Mail senden, verschieben oder löschen und auch nicht als gelesen markieren.
- **Kein Server von uns.** Dein Passwort und ein paar kurze Notizen bleiben in deinem Home Assistant.
- **Die KI wählst du.** Mit einer lokalen verlässt nichts dein Zuhause. Eine Online-KI bekommt den Text der E-Mails, ohne Links und Kontonummern. E-Mails mit einem Anmeldecode bleiben außen vor. Google [darf verwenden, was du mit einem kostenlosen Schlüssel sendest](https://ai.google.dev/gemini-api/terms), außer im Europäischen Wirtschaftsraum, in der Schweiz und im Vereinigten Königreich.
- **Niemand spielt mit deinem Zuhause.** Gefälschte Absender werden aussortiert, ebenso Uhrzeiten und Beträge, die nicht in der E-Mail stehen. Schlösser, Tore und Alarmanlagen stehen nicht zur Auswahl.

## Gut zu wissen

- **Kostenlos und quelloffen.** Ein kostenloser Schlüssel von [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) genügt: Eine Anfrage liest bis zu acht E-Mails, und Vigimail verteilt seine Anfragen über den Tag, innerhalb eines Limits, das du wählst.
- **Schnell.** Mit Gmail und den meisten Postfächern reagiert dein Zuhause wenige Sekunden nach der E-Mail. Sonst innerhalb von 15 Minuten.
- **Andere Postfächer.** Proton Mail braucht seine [Bridge](https://proton.me/mail/bridge) bei dir zu Hause. Outlook.com, Hotmail und Microsoft 365 nehmen keine Passwörter mehr an: Leite die E-Mails an ein anderes Postfach weiter.
- **Mehr für deine Automatisierungen.** Kalender, Sensoren, Ereignisse, Aktionen und Blueprints: [die Rezepte](docs/automations.md) (auf Englisch).
- **Kein Home Assistant?** Eine kleinere [Ausgabe für Google Sheets](google-sheets/README.md) sieht einmal am Tag in Gmail nach (Anleitung auf Englisch).

## Hilfe

Etwas funktioniert nicht, oder du hast eine Idee? [Sag uns Bescheid](https://github.com/iskanderjaiem/vigimail/issues/new/choose). Die Diagnosedatei enthält keine E-Mail, keinen Namen und keinen Betrag. Zum Mitmachen lies [CONTRIBUTING.md](CONTRIBUTING.md) (auf Englisch): Mit einem Demo-Postfach und einer Demo-KI kannst du alles ausprobieren, ohne deine eigenen zu nutzen.

Wenn Vigimail dir hilft: Ein Stern auf [GitHub](https://github.com/iskanderjaiem/vigimail) hilft anderen, es zu finden.

[MIT-Lizenz](LICENSE). Vigimail gehört weder zu Home Assistant noch zu Google oder einem E-Mail-Anbieter.
