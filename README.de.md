<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Frag dein Zuhause nach deinen E-Mails
</h1>

<p align="center"><b>Es antwortet laut, fasst morgens deinen Tag zusammen und handelt, wenn eine E-Mail es sagt.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Version"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 oder neuer">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iskanderjaiem/vigimail" alt="MIT-Lizenz"></a>
</p>

<p align="center"><a href="README.md">English</a> · Deutsch · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

*Wann kommt mein Paket? Was muss ich noch bezahlen? Um wie viel Uhr geht mein Zug am Montag?* Deine E-Mails wissen es. Jetzt kann es dir dein Zuhause sagen.

**Vigimail ist eine Integration für [Home Assistant](https://www.home-assistant.io), die dein Postfach mit der KI deiner Wahl liest.** Stell eine Frage, hör deinen Tag beim Frühstück oder verbinde eine E-Mail mit einer Szene. Alles passiert auf einer Seite im Menü, ohne eine Zeile YAML.

Es funktioniert mit Gmail, iCloud, Yahoo, Proton Mail und den meisten Postfächern mit IMAP. Die KI wählst du: Google Gemini, OpenAI, Claude oder ein lokales Modell mit Ollama.

<div align="center">

![Eine Frage zu einem Paket bekommt ihre Antwort. Dann verbindet ein Satz die nächsten Pakete mit einem Skript, 10 Minuten bevor sie kommen](docs/images/ask.gif)

</div>

## Fragen, zuhören, handeln

**Fragen.** Tippe eine Frage auf der Vigimail-Seite ein oder stell sie dem [Sprachassistenten](https://www.home-assistant.io/voice_control/) deines Zuhauses, auf einem Sprachgerät oder am Handy. Du bekommst den Tag, die Uhrzeit oder den Betrag. Wenn deine E-Mails es nicht verraten, sagt Vigimail das auch.

**Zuhören.** Jeden Morgen kann ein Lautsprecher deinen Tag in ein paar Sätzen zusammenfassen: Lieferungen, Termine, wer auf eine Antwort wartet, was noch zu bezahlen ist. Du wählst die Uhrzeit und den Raum. Er kann warten, bis jemand hereinkommt, und bleibt still, wenn nichts wichtig ist.

**Handeln.** Schreib *Wenn ein Paket angekündigt ist, starte 10 Minuten vorher die Szene Lieferung*. Vigimail findet diese E-Mails, zeigt, was es verstanden hat, und legt eine gewöhnliche Automatisierung an, die du öffnen und ändern kannst. Verschiebt eine spätere E-Mail die Lieferung, zieht dein Zuhause mit.

![Die Vigimail-Seite: die Antwort auf eine Frage, das Neueste vom Tag, was auf dich wartet und was ansteht](docs/images/page.png)

## 10 Ideen für den Anfang

| | Du fragst oder schreibst | Dein Zuhause |
| ---: | --- | --- |
| 1 | *Wann kommt mein Paket?* | nennt den Tag und das Zeitfenster, egal welcher Laden oder Paketdienst |
| 2 | *Wie sieht mein Tag aus?* | erzählt von Lieferungen, Terminen und allem, was eilt. Jeden Morgen von selbst, wenn du magst |
| 3 | *Was muss ich noch bezahlen?* | zählt die offenen Rechnungen auf, mit Betrag und letztem Tag |
| 4 | *Wer wartet auf meine Antwort?* | nennt die Menschen, nicht die Newsletter |
| 5 | *Um wie viel Uhr geht mein Zug am Montag?* | findet das Ticket, auch wenn du es vor zwei Monaten gekauft hast. Frag auch nach der Buchungsnummer |
| 6 | *Wenn ein Paket angekündigt ist, starte 10 Minuten vorher die Szene Lieferung* | macht das bei jedem Paket, auch wenn sich das Zeitfenster verschiebt |
| 7 | *Wenn meine Internetrechnung über 40 € steigt, schalte die Schreibtischlampe ein* | verfolgt jeden Betrag, der in deinen E-Mails wiederkehrt: einen Preis, einen Tarif, einen Kontostand |
| 8 | *Sag mir, wenn der nächtliche Sicherungsbericht ausbleibt* | bemerkt die E-Mail, die fehlt |
| 9 | *Trag meine Schichten in den Kalender ein* | hält ihn aktuell, für dein Wandtablet und deinen Wecker |
| 10 | *Wenn eine Stromabschaltung angekündigt wird, lade am Abend vorher den Akku* | bereitet sich vor, während du an etwas anderes denkst |

Die Fragen 1 bis 5 funktionieren auch laut. Nimm deine eigenen Worte, in deiner Sprache. Egal wer schreibt und wie die E-Mail aussieht: Die KI findet Tage, Uhrzeiten und Beträge, und Vigimail prüft sie anhand der E-Mail.

## Was anders ist

| | Die anderen | Vigimail |
| --- | --- | --- |
| Gmail, Gemini und andere Assistenten | antworten auf einem Bildschirm, wenn du sie öffnest | antwortet im Raum, spricht morgens von selbst und handelt in deinem Zuhause |
| Die [IMAP-Integration](https://www.home-assistant.io/integrations/imap) | gibt dir den Text jeder E-Mail. Du schreibst ein Template für jedes Layout | versteht deine Frage oder deinen Satz, bei jedem Aufbau |
| [Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages) | verfolgt die Pakete der Zusteller, die es kennt | liest jeden Absender, zu jedem Thema. Beide ergänzen sich gut |
| Eine Integration pro Laden oder Anbieter | gibt es nur für einige, und sie bricht, wenn sich deren Website ändert | funktioniert mit allen, die E-Mails schicken |

<!-- ha-marketplace:exclude-start -->
## Installieren

Du brauchst Home Assistant 2026.8 oder neuer.

[![Vigimail im Marketplace öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Öffne den Marketplace (vor Home Assistant 2026.11 hieß er HACS), dann ⋮ > **Benutzerdefinierte Repositorys**.
2. Füge `https://github.com/iskanderjaiem/vigimail` als **Integration** hinzu und lade Vigimail herunter.
3. Gehe zu **Einstellungen > Geräte & Dienste > Integration hinzufügen** und wähle **Vigimail**.

<details>
<summary>Ohne den Marketplace</summary>

Kopiere den Ordner `custom_components/vigimail` in den Ordner `custom_components` deiner Konfiguration, starte Home Assistant neu und mache mit Schritt 3 weiter.
</details>
<!-- ha-marketplace:exclude-end -->

## Einrichten

1. **Dein Postfach.** Gib deine Adresse ein. Vigimail findet den Mailserver und sagt dir, wo du das Passwort bekommst. Gmail, iCloud und Yahoo verlangen ein *App-Passwort*: Es ist in einer Minute erstellt und lässt sich jederzeit widerrufen.
2. **Was es darf.** Alle deine E-Mails außer Werbung lesen, damit es deinen Tag kennt, oder nur die, die du nennst. Laut antworten oder nur auf seiner Seite.
3. **Eine KI.** Vigimail nutzt eine, die dein Home Assistant schon hat: [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) mit einem kostenlosen Schlüssel, [OpenAI](https://www.home-assistant.io/integrations/openai_conversation), [Claude](https://www.home-assistant.io/integrations/anthropic), [Ollama](https://www.home-assistant.io/integrations/ollama) oder [llama.cpp](https://www.home-assistant.io/integrations/llama_cpp) auf deinem eigenen Rechner oder jede andere, die [KI-Tasks](https://www.home-assistant.io/integrations/ai_task) anbietet. Auch ohne KI bemerkt Vigimail, wenn eine E-Mail ausbleibt.
4. **Das ist alles.** Öffne **Vigimail** im Menü: Ein paar Minuten später steht dein Tag da.

## Überall in Home Assistant

Die Seite ist erst der Anfang. Vigimail bringt außerdem mit:

- einen **Kalender** mit allem, was deine E-Mails ankündigen, und Sensoren für das, was auf dich wartet, und für das Neueste vom Tag, bereit für deine Dashboards;
- ein **Gerät für jede Beobachtung**, mit eigenem Kalender, dem Betrag oder der Summe samt früheren Werten und einem Ereignis, wenn etwas geplant, geändert oder abgesagt wird oder ausbleibt;
- eine **Meldung** auf deinen Handys, wenn du eine willst;
- zwei **Aktionen**, `vigimail.ask` und `vigimail.news`, für deine eigenen Skripte.

[Die Rezepte](docs/automations.md) (auf Englisch) zeigen, was du damit machen kannst, und [ein Blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) kümmert sich um das Davor, das Währenddessen und das Danach.

## Wenige KI-Anfragen, mit Absicht

Die Suche nach neuen E-Mails braucht keine KI: Vigimail erledigt sie selbst, sobald dein Mailserver eine ankündigt, und alle 15 Minuten.

Wenn du es alle deine E-Mails lesen lässt, lässt es die Werbung weg, liest die anderen einmal, bis zu acht auf einmal, und behält von jeder nur eine kurze Notiz. Das Neueste vom Tag braucht eine weitere Anfrage, eine Frage eine oder zwei.

Beobachtungen sind noch sparsamer. Nach zwei Rechnungen desselben Absenders merkt sich Vigimail, wo der Betrag steht, und liest die nächsten allein. Die KI kommt zurück, um eine Änderung zu bestätigen, bevor du davon erfährst, und um jede zehnte E-Mail zu prüfen.

Ein Tageslimit, standardmäßig 60 Anfragen, schützt dich vor Überraschungen. Deine Fragen blockiert es nie.

## Deine E-Mails bleiben deine

- **Nur lesen.** Vigimail kann keine E-Mail senden, verschieben oder löschen und markiert sie nicht einmal als gelesen.
- **Kein Server von uns.** Dein Passwort und die kurzen Notizen, die Vigimail 45 Tage lang behält, bleiben in deinem Home Assistant.
- **Was die KI sieht.** Wenn du zustimmst, den Text deiner E-Mails außer Werbung, ohne Links und mit verdeckten Konto- und Kartennummern. Sonst nur die E-Mails, die zu einer Beobachtung passen, und beim Anlegen einer Beobachtung eine Liste von Absendern und Betreffzeilen zur Auswahl.
- **Keine Anmeldecodes.** E-Mails mit einem Einmalcode bleiben außen vor: Weder die KI noch dein Lautsprecher bekommt sie.
- **Wer fragen kann.** Die Seite ist für die Administratoren deines Home Assistant. Laut fragen können alle im Haus, solange du es nicht abschaltest.
- **Die KI wählst du.** Mit einer lokalen verlässt nichts dein Zuhause. Online-Anbieter haben eigene Regeln. Google zum Beispiel [darf verwenden, was du mit einem kostenlosen Schlüssel sendest](https://ai.google.dev/gemini-api/terms), und bittet darum, keine persönlichen Daten zu senden. Ausgenommen sind der Europäische Wirtschaftsraum, die Schweiz und das Vereinigte Königreich: Dort gelten für kostenlose Schlüssel die Regeln der bezahlten.

## Postfächer

| Postfach | Zugang |
| --- | --- |
| Gmail, Google Workspace, iCloud, Yahoo, AOL | mit einem App-Passwort |
| GMX, WEB.DE, T-Online, andere Anbieter, eigene Domain | der Server wird gefunden, oder du gibst ihn ein. Bei GMX und WEB.DE musst du IMAP zuerst in den Einstellungen erlauben |
| Proton Mail | mit [Proton Mail Bridge](https://proton.me/mail/bridge) bei dir zu Hause |
| Outlook.com, Hotmail, Microsoft 365 | nicht direkt: Microsoft nimmt keine Passwörter mehr an. Leite die E-Mails, um die es geht, an ein anderes Postfach weiter |
| Tuta | nein, es gibt keinen IMAP-Zugang |

## Fragen

### Funktioniert es mit Gmail?

Ja, mit einem App-Passwort. Du musst kein Google-Cloud-Projekt anlegen. Vigimail sieht auch die E-Mails, die ein Filter aus dem Posteingang heraushält.

### Ist es kostenlos?

Ja, und quelloffen. Eine lokale KI kostet nichts. Ein kostenloser Schlüssel von Google Gemini auch nicht: Ist sein Tageslimit erreicht, warten deine E-Mails.

### Welchen Sprachassistenten brauche ich?

Für die Seite keinen. Um laut zu fragen, reicht jeder [Assistent von Home Assistant](https://www.home-assistant.io/voice_control/), am Handy oder auf einem Sprachgerät. Der einfache kennt die üblichen Fragen in sechs Sprachen. Einer mit KI versteht sie alle.

### Wie schnell ist es?

Eine Frage dauert ein paar Sekunden. Mit Gmail und den meisten Postfächern liest eine Beobachtung eine E-Mail wenige Sekunden nach ihrer Ankunft. Sonst innerhalb von 15 Minuten.

### Kann eine E-Mail mein Zuhause austricksen?

Jeder kann dir schreiben, deshalb ist Vigimail vorsichtig. Eine E-Mail mit gefälschtem Absender wird übergangen, wenn dein Mailanbieter sie erkennt. Eine Uhrzeit oder ein Betrag wird abgelehnt, wenn sie nicht in der E-Mail stehen, ebenso ein Datum, das ihr widerspricht. Nur der Absender eines Termins kann ihn verschieben. Die KI hat keine Werkzeuge und beantwortet nur Fragen, und Links landen nie in deinen Meldungen.

Trotzdem kann sich eine KI irren, und jeder kann dir schreiben. Deshalb bietet die Seite kein Schloss, kein Tor und keinen Alarm an.

### Und ohne Home Assistant?

Eine kleinere [Ausgabe für Google Sheets](google-sheets/README.md) sieht einmal am Tag in ein Gmail-Postfach. Sie braucht nur ein Google-Konto (Anleitung auf Englisch).

## Hilfe

- Etwas funktioniert nicht? [Sag uns Bescheid](https://github.com/iskanderjaiem/vigimail/issues/new/choose), mit der Diagnosedatei (Vigimail > ⋮ > *Diagnosedaten herunterladen*). Sie enthält keine E-Mail, keinen Namen und keinen Betrag.
- Du willst helfen? Lies [CONTRIBUTING.md](CONTRIBUTING.md) (auf Englisch). Mit einem Demo-Postfach und einer Demo-KI kannst du alles ausprobieren, ohne deine eigenen zu nutzen.
- Dein Zuhause liest jetzt deine E-Mails? Ein Stern auf [GitHub](https://github.com/iskanderjaiem/vigimail) hilft anderen, Vigimail zu finden.

[MIT-Lizenz](LICENSE). Vigimail gehört weder zu Home Assistant noch zu Google oder einem E-Mail-Anbieter.
