# Contributing

Ideas, translations and code are welcome. For something big, open an issue first.

## Try it without your own mailbox

You need Python 3.14, [uv](https://docs.astral.sh/uv/) and a Home Assistant to play with, not the one that runs your home.

1. Copy `custom_components/vigimail` and `scripts/demo/demo_ai` into its `custom_components` folder, and add `demo_ai:` to `configuration.yaml`.
2. Run `python scripts/demo/mailbox.py`. It starts a mailbox with a year of invented emails on port 1143.
3. Add Vigimail with the address `alex@home.example` and the password `demo`. When the server is not found, enter `127.0.0.1`, port `1143`, no security. Then open Vigimail in the menu.
4. Type `d` in the terminal to receive a parcel that is delivered, `v` for a video call in two minutes, `f` for a camera that is offline. The terminal shows the other letters.

## Test

```sh
python scripts/setup.py            # or --oldest, for the oldest supported Home Assistant
.venv/bin/pytest
.venv/bin/ruff check && .venv/bin/ruff format
```

The tests use a real IMAP server that lives in memory and an AI made of plain rules, so they need no account and no key.

## Where things are

| File | Role |
| --- | --- |
| `mailbox.py`, `providers.py` | talk to the mail server, and find it |
| `mailtext.py`, `amounts.py` | turn an email into text, amounts and dates into numbers |
| `prompts.py`, `assistant.py` | ask the AI, and check what it answers |
| `learner.py` | do without the AI once the format is known |
| `coordinator.py`, `moments.py` | decide what to read, keep the dates, compare, and speak up |
| `inbox.py` | turn every email into a short note, when the person agreed |
| `questions.py`, `voice.py`, `llm.py` | answer questions, typed or asked aloud |
| `morning.py`, `speak.py` | write the news of the day, and say them |
| `discovery.py`, `review.py`, `config_flow.py` | from a sentence to a watch |
| `devices.py`, `actions.py` | what the home can do, and from a watch to an automation |
| `page.py`, `frontend/page.js` | the page in the menu. One file, no build step |

## Translate

Copy `en.json` in both `translations/` (dialogs and entities) and `messages/` (alerts, page and voice), and translate the values. The `voice_` lists hold what people can say: write them the way they ask in your language, not word for word. Keep what is between braces. `{days:day|days}` holds the singular and the plural.

The Marketplace shows `README.de.md` instead of `README.md` to people who use German, and so on for each language. When you change one, change the others.

The tests check that nothing is missing.

Write the way a person speaks, short, without jargon.

## Never in a commit

Real emails, names, amounts, addresses or keys, not even in a test. Invent them, under a `.example` domain.
