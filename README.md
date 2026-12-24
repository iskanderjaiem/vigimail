<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Ask your home about your emails
</h1>

<p align="center"><b>It answers aloud, and your devices act when an email says so.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Release"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0E6F78" alt="MIT license"></a>
</p>

<p align="center">English · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

**Vigimail is a [Home Assistant](https://www.home-assistant.io) integration that reads your mailbox with the AI of your choice:** Google Gemini, OpenAI, Claude, or a local one with Ollama. It works with Gmail, iCloud, Yahoo, Proton Mail and most mailboxes with IMAP. Everything is on one page of the menu, without YAML.

<div align="center">

![A question about a parcel gets its answer. Then one sentence makes the kitchen speaker announce the parcels that are delivered](docs/images/ask.gif)

</div>

## An email comes, your home acts

| The email | Your home |
| --- | --- |
| 📦 Your parcel has been delivered | says so in the kitchen |
| 🏬 Your parcel waits at the pick-up point | reminds you when you open the front door |
| 🎥 Your video call is at 2 pm | turns the office lamp red and pauses the robot vacuum until the call is over |
| 🏫 A message from the school, your boss or a client | turns on the alert lamp until you have read it |
| 🧾 Your internet bill, higher than last month | turns the alert lamp red until you have seen it |
| 📷 Your camera is offline | restarts its smart plug |

One sentence is enough: *During my video calls, turn the office lamp red.* Vigimail finds these emails, shows what it understood, and makes an ordinary automation that you can open and change. It works with your lights, plugs, speakers, heating, shutters, robots, scenes and scripts.

## Ask, or just listen

*When does my parcel arrive? What do I still have to pay? What time is my train on Monday?* Ask on the page, or aloud with the [voice assistant](https://www.home-assistant.io/voice_control/) of your home. When your emails do not tell, Vigimail says so.

Every morning, a speaker can also sum up your day: deliveries, appointments, bills, who waits for an answer. It stays silent when nothing matters.

![The Vigimail page: the answer to a question, the news of the day, what waits for you and what comes up](docs/images/page.png)

## What makes it different

- **Gemini, ChatGPT and the others** answer on a screen, when you ask. Vigimail speaks in the room and acts on your home.
- **The [IMAP integration](https://www.home-assistant.io/integrations/imap)** hands you raw text, and you write a template for each sender. Here, one sentence covers them all.
- **[Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages)** follows the parcels of the carriers it knows. Vigimail reads any sender, for anything. They go well together.

<!-- ha-marketplace:exclude-start -->
## Install

You need Home Assistant 2026.8 or newer.

[![Open the Marketplace on Vigimail](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Press the button above, or open the Marketplace, choose **Add from link** and paste `https://github.com/iskanderjaiem/vigimail`. Install Vigimail, then restart Home Assistant. (Before Home Assistant 2026.11, the Marketplace is called HACS: ⋮ > **Custom repositories**, type **Integration**.)
2. Go to **Settings > Devices & services > Add integration** and choose **Vigimail**.
3. Type your address. Vigimail finds the mail server, and tells you where to get an *app password* when your mailbox wants one, as Gmail, iCloud and Yahoo do.
4. Choose what it may read: all your emails except advertisements, or only the ones you name.
5. Open **Vigimail** in the menu. If Home Assistant has no AI yet, the page helps you add one.

<details>
<summary>Without the Marketplace</summary>

Copy the folder `custom_components/vigimail` into the `custom_components` folder of your configuration, restart Home Assistant, then go on with step 2.
</details>
<!-- ha-marketplace:exclude-end -->

## Your emails stay yours

- **Read only.** Vigimail cannot send, move or delete an email, nor mark it as read.
- **No server of ours.** Your password, and a few short notes, stay in your Home Assistant.
- **You choose the AI.** With a local one, nothing leaves your home. An online one gets the text of the emails, without links and account numbers. Emails with a sign-in code are left aside. Google [may use what you send](https://ai.google.dev/gemini-api/terms) with a free key, except in the European Economic Area, Switzerland and the United Kingdom.
- **Nobody plays with your home.** Forged senders are set aside, and so are hours and amounts that are not in the email. Locks, gates and alarms are not in the list.

## Good to know

- **Free and open source.** A free key of [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) is enough: one request reads up to eight emails, and Vigimail spreads its requests over the day, within a limit that you choose.
- **Quick.** With Gmail and most mailboxes, your home reacts a few seconds after the email. Otherwise, within 15 minutes.
- **Other mailboxes.** Proton Mail needs its [Bridge](https://proton.me/mail/bridge) at home. Outlook.com, Hotmail and Microsoft 365 no longer accept passwords: forward the emails to another mailbox.
- **More for your automations.** Calendars, sensors, events, actions and blueprints: [see the recipes](docs/automations.md).
- **No Home Assistant?** A smaller [edition for Google Sheets](google-sheets/README.md) watches Gmail once a day.

## Help

Something does not work, or you have an idea? [Tell us](https://github.com/iskanderjaiem/vigimail/issues/new/choose). The diagnostics file holds no email, name or amount. To take part, read [CONTRIBUTING.md](CONTRIBUTING.md): a demo mailbox and a demo AI let you try everything without your own.

If Vigimail helps you, a star on [GitHub](https://github.com/iskanderjaiem/vigimail) helps others find it.

[MIT license](LICENSE). Vigimail is not affiliated with Home Assistant, Google or any mail provider.
