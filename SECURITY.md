# Security

Please report a vulnerability in private, with [this form](https://github.com/iskanderjaiem/vigimail/security/advisories/new). Do not open a public issue.

## What Vigimail relies on

- **The mailbox is opened read-only** (IMAP `EXAMINE` and `BODY.PEEK`). The tests run against a server that refuses everything else.
- **The password** is stored by Home Assistant with the other credentials. An app password limits what it opens, and can be revoked.
- **Emails are untrusted.** Hidden text and links are removed before the AI reads. The AI has no tools. Hours, amounts and quotes that are not in the email are refused. What an email says is always shown as plain text, in the dialogs, in the alerts and on the page.
- **Codes to sign in** are recognised by their words, in the six languages, and left aside when all the emails are read or a question is asked. An unusual one can get through: the AI is then told to ignore it.
- **What is remembered**: the last values, dates, subjects of emails, and short masked pieces of the sentence around an amount. When the person lets Vigimail read all the emails, also one sentence about each of them, for 45 days. Never a whole email.
- **Who can ask.** The page and its commands are for administrators. Answers aloud can be turned off. An assistant that uses an AI gets a short answer, never the emails. The sensors and the calendar can be seen by everybody who has an account on this Home Assistant.
- **What an email can start.** Only what the person linked to it. The page offers no lock, no gate and no alarm.
