# Vigimail for Google Sheets

[Français](README.fr.md)

The same idea without Home Assistant. A script in a Google Sheet reads your Gmail once a day and writes to you only when something matters. It is free and runs at Google, even when your computer is off.

## Install

1. Create a Gemini key on [aistudio.google.com/apikey](https://aistudio.google.com/apikey). It is free.
2. Create a [new Google Sheet](https://sheets.new). Open **Extensions > Apps Script**.
3. Replace what is there with the content of [Vigimail.gs](Vigimail.gs), save, and reload the Sheet.
4. In the new **Vigimail** menu, choose **1. Install**. Google asks for your permission. It warns that the app is not verified, because it is your own copy: choose *Advanced*, then *Go to…*.
5. Paste your key when asked.

## Add a watch

Write a sentence in an empty row and tick the box in front of it. The next check fills in the rest, and learns the current situation without telling you anything. **Vigimail > Check now** does it at once.

| Column | Role |
| --- | --- |
| Kind | a **change** in a value, an **announcement**, a **missing email**, **dates** to remember, or a **total** for the month |
| Gmail search | which emails to read, in the [language of Gmail](https://support.google.com/mail/answer/7190) |
| Read on day | leave it empty to read every day, or enter a day of the month |
| Expected on day | tells you when the email has not come five days later. Guessed from the past year |
| Or silent for (days) | the same for emails that come irregularly |
| Threshold | for a change, the percentage to ignore. For a total, the amount to warn you about |
| What I know | the last values. You can correct them |

## Good to know

- After two emails of the same sender, the script finds the amount alone. Gemini comes back to confirm a change, and to check one email in ten.
- A check asks Gemini 40 questions at most. The remaining emails are read the next day.
- The script only reads your Gmail, and sends you emails. Google shows a wider permission because it has no read-only one for scripts of this kind.
- Bank account numbers, card numbers and links are removed from the text before Gemini sees it. What Google does with it depends on [the terms of Gemini](https://ai.google.dev/gemini-api/terms) and on where you live.
- **Vigimail > Stop** ends everything. To remove it, delete the Sheet.
