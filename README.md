<!-- ha-marketplace:exclude-start -->
<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="Vigimail" height="90">
  </picture>
  <br>Ask your home about your emails
</h1>

<p align="center"><b>It answers aloud, sums up your day in the morning, and acts when an email says so.</b></p>

<p align="center">
  <a href="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml"><img src="https://github.com/iskanderjaiem/vigimail/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/iskanderjaiem/vigimail/releases"><img src="https://img.shields.io/github/v/release/iskanderjaiem/vigimail" alt="Release"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.8%2B-0E6F78" alt="Home Assistant 2026.8 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/iskanderjaiem/vigimail" alt="MIT license"></a>
</p>

<p align="center">English · <a href="README.de.md">Deutsch</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.nl.md">Nederlands</a></p>
<!-- ha-marketplace:exclude-end -->

*When does my parcel arrive? What do I still have to pay? What time is my train on Monday?* Your emails know. Now your home can tell you.

**Vigimail is a [Home Assistant](https://www.home-assistant.io) integration that reads your mailbox with the AI of your choice.** Ask a question, hear your day over breakfast, or link an email to a scene. Everything happens on one page in the menu, without a line of YAML.

It works with Gmail, iCloud, Yahoo, Proton Mail and most mailboxes with IMAP. You choose the AI: Google Gemini, OpenAI, Claude, or a local model with Ollama.

<div align="center">

![A question about a parcel gets its answer. Then one sentence links the next parcels to a script, 10 minutes before they come](docs/images/ask.gif)

</div>

## Ask, listen, act

**Ask.** Type a question on the Vigimail page, or say it to the [voice assistant](https://www.home-assistant.io/voice_control/) of your home, on a voice device or on your phone. You get the day, the hour or the amount. When your emails do not tell, Vigimail says so.

**Listen.** Every morning, a speaker can sum up your day in a few sentences: deliveries, appointments, who waits for an answer, what is left to pay. You choose the hour and the room. It can wait until somebody walks in, and it stays silent when nothing matters.

**Act.** Write *When a parcel is planned, run the Delivery scene 10 minutes before*. Vigimail finds these emails, shows what it understood, and makes an ordinary automation that you can open and change. When a later email moves the delivery, your home follows.

![The Vigimail page: the answer to a question, the news of the day, what waits for you and what comes up](docs/images/page.png)

## 10 ideas to start with

| | You ask, or write | Your home |
| ---: | --- | --- |
| 1 | *When does my parcel arrive?* | gives the day and the slot, whatever the shop or the carrier |
| 2 | *What does my day look like?* | tells the deliveries, the appointments and what is urgent. By itself every morning, if you like |
| 3 | *What do I still have to pay?* | lists the bills that wait for you, with their amounts and the last day |
| 4 | *Who is waiting for my answer?* | names the people, not the newsletters |
| 5 | *What time is my train on Monday?* | finds the ticket, even bought two months ago. Ask for the booking reference too |
| 6 | *When a parcel is planned, run the Delivery scene 10 minutes before* | does it for every parcel, even when the slot moves |
| 7 | *When my internet bill goes above €40, turn on the desk lamp* | follows any amount that comes back in your emails: a price, a rate, a balance |
| 8 | *Tell me if the nightly backup report does not come* | notices the email that is missing |
| 9 | *Put my work shifts in the calendar* | keeps it up to date, for your wall tablet and your alarm clock |
| 10 | *When a power cut is announced, charge the battery the evening before* | gets ready while you think of something else |

Questions 1 to 5 also work aloud. Use your own words, in your own language. Whoever writes, and whatever the email looks like, the AI finds the days, the hours and the amounts, and Vigimail checks them against the email.

## What makes it different

| | The others | Vigimail |
| --- | --- | --- |
| Gmail, Gemini and other assistants | answer on a screen, when you open them | answers in the room, speaks first in the morning, and acts on your home |
| The [IMAP integration](https://www.home-assistant.io/integrations/imap) | hands you the text of each email. You write a template for each layout | understands your question or your sentence, in any layout |
| [Mail and Packages](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages) | follows the parcels of the carriers it knows | reads any sender, for anything. They go well together |
| One integration for each shop or supplier | exists for a few of them, and breaks when their website changes | works with all those that send emails |

<!-- ha-marketplace:exclude-start -->
## Install

You need Home Assistant 2026.8 or newer.

[![Open the Marketplace on Vigimail](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iskanderjaiem&repository=vigimail&category=integration)

1. Open the Marketplace (called HACS before Home Assistant 2026.11), then ⋮ > **Custom repositories**.
2. Add `https://github.com/iskanderjaiem/vigimail` as an **Integration**, and download Vigimail.
3. Go to **Settings > Devices & services > Add integration** and choose **Vigimail**.

<details>
<summary>Without the Marketplace</summary>

Copy the folder `custom_components/vigimail` into the `custom_components` folder of your configuration, restart Home Assistant, then do step 3.
</details>
<!-- ha-marketplace:exclude-end -->

## Set up

1. **Your mailbox.** Type your address. Vigimail finds the mail server and tells you where to get the password. Gmail, iCloud and Yahoo want an *app password*, which takes a minute to create and can be revoked at any time.
2. **What it may do.** Read all your emails except advertisements, so that it knows your day, or only the ones you name. Answer aloud, or only on its page.
3. **An AI.** Vigimail uses one that your Home Assistant has: [Google Gemini](https://www.home-assistant.io/integrations/google_generative_ai_conversation) with a free key, [OpenAI](https://www.home-assistant.io/integrations/openai_conversation), [Claude](https://www.home-assistant.io/integrations/anthropic), [Ollama](https://www.home-assistant.io/integrations/ollama) or [llama.cpp](https://www.home-assistant.io/integrations/llama_cpp) on your own computer, or any other that offers [AI Task](https://www.home-assistant.io/integrations/ai_task). Without an AI, Vigimail can still notice emails that do not arrive.
4. **That is all.** Open **Vigimail** in the menu: a few minutes later, your day is there.

## Everywhere in Home Assistant

The page is only the beginning. Vigimail also adds:

- a **calendar** with everything your emails plan, and sensors for what waits for you and for the news of the day, ready for your dashboards;
- a **device for each watch**, with its own calendar, the amount or the total with their past values, and an event when something is planned, changed, called off or missing;
- an **alert** on your phones, when you want one;
- two **actions**, `vigimail.ask` and `vigimail.news`, for your own scripts.

[The recipes](docs/automations.md) show what to do with them, and [a blueprint](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiskanderjaiem%2Fvigimail%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fvigimail%2Faround.yaml) handles before, during and after an event.

## Few AI requests, on purpose

Looking for new emails uses no AI: Vigimail does it by itself, as soon as your mail server announces one, and every 15 minutes.

If you let it read all your emails, it leaves the advertisements out, reads the others once, up to eight at a time, and only keeps a short note of each. The news of the day takes one more request, a question one or two.

Watches are even lighter. After two bills from the same sender, Vigimail remembers where the amount is written and reads the next ones alone. The AI comes back to confirm a change before you are told, and to check one email in ten.

A daily limit, 60 requests by default, protects you from surprises. It never blocks your questions.

## Your emails stay yours

- **Read only.** Vigimail cannot send, move or delete an email, and does not even mark it as read.
- **No server of ours.** Your password, and the short notes that Vigimail keeps for 45 days, stay in your Home Assistant.
- **What the AI sees.** If you agree, the text of your emails except advertisements, without links and with bank account and card numbers hidden. Otherwise only the emails that match a watch and, when you create one, a list of senders and subjects to choose from.
- **No sign-in codes.** Emails that bring a one-time code are left aside: neither the AI nor your speaker gets them.
- **Who can ask.** The page is for the administrators of your Home Assistant. Anybody at home can ask aloud, unless you turn that off.
- **Which AI is your choice.** With a local one, nothing leaves your home. Online ones have their own rules. Google, for example, [may use what you send](https://ai.google.dev/gemini-api/terms) with a free key and asks not to send personal information, except in the European Economic Area, Switzerland and the United Kingdom, where free keys follow the rules of paid ones.

## Mailboxes

| Mailbox | Access |
| --- | --- |
| Gmail, Google Workspace, iCloud, Yahoo, AOL | with an app password |
| Fastmail, GMX, internet providers, your own domain | the server is found for you, or you enter it |
| Proton Mail | with [Proton Mail Bridge](https://proton.me/mail/bridge) running at home |
| Outlook.com, Hotmail, Microsoft 365 | not directly: Microsoft no longer accepts passwords. Forward the emails to follow to another mailbox |
| Tuta | no, it has no IMAP access |

## Questions

### Does it work with Gmail?

Yes, with an app password. There is no Google Cloud project to create. Vigimail also sees the emails that a filter keeps out of the inbox.

### Is it free?

Yes, and open source. A local AI costs nothing. Neither does a free key of Google Gemini: when its daily limit is reached, your emails wait.

### Which voice assistant do I need?

None for the page. To ask aloud, any [assistant of Home Assistant](https://www.home-assistant.io/voice_control/), on your phone or on a voice device. The basic one knows the usual questions in six languages. One that uses an AI understands them all.

### How fast is it?

A question takes a few seconds. With Gmail and most mailboxes, a watch reads an email a few seconds after it comes. Otherwise, within 15 minutes.

### Can an email trick my home?

Anybody can write to you, so Vigimail is careful. An email with a forged sender is left aside when your mail provider spots it. An hour or an amount that is not in the email is refused, and so is a date that contradicts it. Only the sender of a date can move it. The AI has no tools and only answers questions, and links never reach your alerts.

An AI can still be wrong, and anybody can write to you. That is why the page offers no lock, no gate and no alarm.

### And without Home Assistant?

A smaller [edition for Google Sheets](google-sheets/README.md) watches a Gmail mailbox once a day. It needs nothing but a Google account.

## Help

- Something does not work? [Tell us](https://github.com/iskanderjaiem/vigimail/issues/new/choose), with the diagnostics file (Vigimail > ⋮ > *Download diagnostics*). It holds no email, name or amount.
- Want to help? Read [CONTRIBUTING.md](CONTRIBUTING.md). A demo mailbox and a demo AI let you try everything without your own.
- Does your home read your emails now? A star on [GitHub](https://github.com/iskanderjaiem/vigimail) helps other people find Vigimail.

[MIT license](LICENSE). Vigimail is not affiliated with Home Assistant, Google or any mail provider.
