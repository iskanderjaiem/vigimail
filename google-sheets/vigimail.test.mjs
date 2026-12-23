// Runs the script with a pretend Gmail, Sheet and Gemini: node --test google-sheets/vigimail.test.mjs
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

process.env.TZ = 'Europe/Paris';
const CODE = readFileSync(new URL('./Vigimail.gs', import.meta.url), 'utf8');
const DAY = 24 * 60 * 60 * 1000;

/** A Google account with one Sheet. */
function world({ language = 'en', gemini, now = '2026-12-23T08:00:00' }) {
  const w = { mails: [], sent: [], store: {}, user: { vigimail_key: 'k' }, triggers: [], calls: [], cells: {}, alerts: [], down: false, now: new Date(now).getTime() };
  class Clock extends Date {
    constructor(...parts) { if (parts.length) super(...parts); else super(w.now); }
    static now() { return w.now; }
  }
  const properties = store => () => ({ getProperty: key => store[key] ?? null, setProperty: (key, value) => { store[key] = value; } });
  const sheet = name => {
    const rows = (w.cells[name] ??= []);
    const range = (row, column, height = 1, width = 1) => {
      const chain = new Proxy({}, {
        get: (_, method) => ({
          getValues: () => Array.from({ length: height }, (_, y) => Array.from({ length: width }, (_, x) => rows[row + y - 1]?.[column + x - 1] ?? '')),
          setValues: values => {
            assert.equal(values.length, height);
            values.forEach((line, y) => { assert.equal(line.length, width); line.forEach((value, x) => { (rows[row + y - 1] ??= [])[column + x - 1] = value; }); });
            return chain;
          },
        })[method] ?? (() => chain),
      });
      return chain;
    };
    return { getRange: range, getLastRow: () => rows.length, setFrozenRows() {}, setColumnWidth() {}, hideColumns() {} };
  };
  const book = { getSheetByName: name => (w.cells[name] ? sheet(name) : null), insertSheet: name => { w.cells[name] = []; return sheet(name); }, getUrl: () => 'https://sheet.example' };
  const ui = { Button: { OK: 1 }, ButtonSet: {}, alert: text => w.alerts.push(text), createMenu: () => ({ addItem() { return this; }, addToUi() {} }), prompt: () => ({ getResponseText: () => 'key', getSelectedButton: () => 1 }) };
  const validation = { requireValueInList: () => validation, build: () => ({}) };
  const trigger = action => ({ timeBased() { return this; }, everyDays() { return this; }, atHour() { return this; }, create() { w.triggers.push({ getHandlerFunction: () => action }); } });
  const context = vm.createContext({
    Date: Clock, console,
    GmailApp: { search: () => [w.mails.filter(mail => mail.time <= w.now)], getMessagesForThreads: threads => threads },
    LockService: { getDocumentLock: () => ({ tryLock: () => true, releaseLock() {} }) },
    MailApp: { sendEmail: (to, subject, body) => { if (w.mailFails) throw new Error('quota'); w.sent.push({ to, subject, body: body.replace(/[\u00a0\u202f]/g, ' ') }); } },
    PropertiesService: { getDocumentProperties: properties(w.store), getUserProperties: properties(w.user) },
    ScriptApp: { getProjectTriggers: () => [...w.triggers], deleteTrigger: one => w.triggers.splice(w.triggers.indexOf(one), 1), newTrigger: trigger },
    Session: { getEffectiveUser: () => ({ getEmail: () => 'alex@home.example' }), getActiveUserLocale: () => language, getScriptTimeZone: () => 'Europe/Paris' },
    SpreadsheetApp: { getActive: () => book, getUi: () => ui, newDataValidation: () => validation },
    UrlFetchApp: { fetch: (url, request) => {
      const prompt = JSON.parse(request.payload).contents[0].parts[0].text;
      if (w.down) return { getResponseCode: () => 503, getContentText: () => '{"error":{"message":"overloaded"}}' };
      w.calls.push(prompt);
      const answer = prompt.startsWith('Answer {') ? { ok: true } : prompt.startsWith('You set up') ? w.setup : gemini(prompt, w);
      return { getResponseCode: () => 200, getContentText: () => JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(answer) }] } }] }) };
    } },
    Utilities: {
      Charset: {}, DigestAlgorithm: { MD5: 'md5' }, sleep() {}, getUuid: () => `${Object.keys(w.store).length}${Math.random()}`.replace('0.', ''),
      base64Encode: bytes => Buffer.from(bytes).toString('base64'), computeDigest: (_, text) => [...createHash('md5').update(text).digest()],
      formatDate: (date, zone, format) => { assert.equal(format, 'yyyy-MM-dd'); return new Intl.DateTimeFormat('en-CA', { timeZone: zone }).format(date); },
    },
  });
  vm.runInContext(CODE, context);
  w.run = context;
  w.receive = (when, from, subject, body) => w.mails.push({
    time: new Date(when).getTime(), getId: () => `${when}${from}${subject}${body.length}`, getDate: () => new Date(when), getFrom: () => from,
    getSubject: () => subject, getPlainBody: () => body, getBody: () => body, getAttachments: () => [],
  });
  w.watch = (request, cells = {}) => { const row = w.cells.Vigimail; const next = row.findIndex((line, i) => i && !line[0]); const line = row[next]; line[0] = true; line[1] = request; Object.entries(cells).forEach(([i, value]) => { line[i] = value; }); return line; };
  w.check = when => { if (when) w.now = new Date(when).getTime(); w.sent.length = 0; return context.check(); };
  context.install();
  w.calls.length = 0;
  return w;
}

const email = prompt => prompt.split('<email>\n')[1];
const readBill = prompt => {
  const amount = email(prompt).match(/(?:amount is|montant est de) (€?[\d.,]+ ?€?)/);
  const line = email(prompt).match(/(?:line|ligne) (\d+)/);
  return { relevant: true, items: amount ? [{ label: line ? line[1] : 'Total', value: amount[1] }] : [], summary: 'A bill.' };
};
const bill = (w, when, amount, line = '') => w.receive(when, 'Kilowatt & Co <billing@kilowatt.example>', `Your bill of ${when.slice(0, 7)}`,
  `Hello Alex,\nYour bill ${line ? `for line ${line} ` : ''}is ready.\nThe amount is €${amount} and will be taken on 21/12/2026.\nThanks`);
const BILL = { name: 'Electricity', kind: 'change', search: 'kilowatt', threshold: 0, pdf: false };

test('a bill that changes', () => {
  const w = world({ gemini: readBill });
  w.setup = BILL;
  for (const month of ['08', '09', '10', '11', '12']) bill(w, `2026-${month}-14T09:00:00`, '45.20');
  const row = w.watch('Tell me when my electricity bill changes');
  w.check();
  assert.equal(w.sent.length, 0);
  assert.deepEqual([row[2], row[3], row[4], row[6]], ['Electricity', 'Change', 'kilowatt', 14]);
  assert.equal(row[10], 'Total = €45.20');
  assert.equal(w.calls.length, 3); // The setup, then two emails: the third needs nobody

  bill(w, '2027-01-14T09:00:00', '45.20');
  w.check('2027-01-15T08:00:00');
  assert.equal(w.sent.length + w.calls.length, 3);

  bill(w, '2027-02-14T09:00:00', '52.90');
  w.mailFails = true;
  assert.throws(() => w.check('2027-02-15T08:00:00'), /quota/);
  w.mailFails = false;
  w.check();
  assert.equal(w.sent[0].subject, 'Vigimail: Electricity');
  assert.match(w.sent[0].body, /^€45\.20 → €52\.90 \(\+17%\)\nEmail “Your bill of 2027-02”, February 14/);
  w.check('2027-02-16T08:00:00');
  assert.equal(w.sent.length, 0);

  // March never comes
  w.check('2027-03-19T08:00:00');
  assert.equal(w.sent.length, 0);
  w.check('2027-03-20T08:00:00');
  assert.match(w.sent[0].body, /expected around March 14 has not arrived\. The last one came on February 14\./);
  w.check('2027-03-21T08:00:00');
  assert.equal(w.sent.length, 0);
});

test('several lines, doubles, small changes, in French', () => {
  const w = world({ gemini: readBill, language: 'fr_FR' });
  w.setup = { ...BILL, name: 'Téléphones' };
  const receive = (when, line, amount) => w.receive(when, 'Lune Mobile <factures@lune.example>', 'Votre facture',
    `Bonjour,\nVotre facture pour la ligne ${line} est prête.\nSon montant est de ${amount}€. Il sera prélevé bientôt.`);
  receive('2026-12-10T09:00:00', '0100000001', '0,99');
  receive('2026-12-14T09:00:00', '0900000003', '23,99');
  const row = w.watch('Préviens-moi si une ligne change de prix', { 8: 0.1 });
  w.check();
  assert.equal(row[10].replace(/\u00a0/g, ' '), '0100000001 = 0,99 €\n0900000003 = 23,99 €');
  const read = w.calls.length;

  receive('2027-01-14T09:00:00', '0900000003', '24,99');
  w.check('2027-01-15T08:00:00');
  assert.equal(w.sent.length, 0);
  receive('2027-01-16T09:00:00', '0100000001', '19,99');
  receive('2027-01-16T09:01:00', '0100000001', '19,99');
  receive('2027-01-17T09:00:00', '0900000003', '26,99');
  w.check('2027-01-18T08:00:00');
  assert.equal(w.sent.length, 1);
  assert.match(w.sent[0].body, /■ Téléphones\n0100000001 : 0,99 € → 19,99 €/);
  assert.match(w.sent[0].body, /0900000003 : 23,99 € → 26,99 € \(\+13 %\)\nE-mail « Votre facture », 17 janvier/);
  assert.equal(w.sent[0].body.match(/19,99/g).length, 1);
  assert.equal(w.calls.length, read + 3); // Every change is confirmed
});

test('an announcement', () => {
  const w = world({ gemini: prompt => ({ match: /late/.test(email(prompt)), quote: 'your parcel is late', summary: 'Two days late.' }) });
  w.setup = { name: 'Late parcel', kind: 'event', search: 'parcel' };
  const from = 'Parcel Pigeon <hello@pigeon.example>';
  w.receive('2026-12-01T09:00:00', from, 'Old news', 'Sorry, your parcel is late.');
  w.watch('Tell me if a parcel is late');
  w.check();
  w.receive('2026-12-23T10:00:00', from, 'Shipped', 'It left.');
  w.receive('2026-12-23T11:00:00', from, 'Oops', 'Sorry, your parcel is late.');
  w.check('2026-12-24T08:00:00');
  assert.equal(w.sent.length, 1);
  assert.match(w.sent[0].body, /^Two days late\./);
});

test('dates to remember', () => {
  const w = world({ gemini: () => ({ relevant: true, summary: 'A trial.', items: [{ label: 'Trial ends', date: '2027-01-15', written: 'January 15' }] }) });
  w.setup = { name: 'Trials', kind: 'deadline', search: 'trial' };
  w.receive('2026-12-16T09:00:00', 'Popcorn TV <tv@popcorn.example>', 'Welcome', 'Your free trial ends on January 15.');
  const row = w.watch('Remind me before my free trials end');
  w.check();
  assert.equal(row[10], '2027-01-15 = Trial ends');
  assert.equal(w.sent.length, 0);
  w.check('2027-01-08T08:00:00');
  assert.match(w.sent[0].body, /^Trial ends: in 7 days, on January 15/);
  w.check('2027-01-09T08:00:00');
  assert.equal(w.sent.length, 0);
  w.check('2027-01-14T08:00:00');
  assert.match(w.sent[0].body, /^Trial ends: tomorrow/);
  w.check('2027-01-16T08:00:00');
  assert.equal(row[10], '');
});

test('a total for the month', () => {
  const w = world({ gemini: readBill });
  w.setup = { name: 'Meals', kind: 'total', search: 'noodle', threshold: 100 };
  const meal = (when, amount) => w.receive(when, 'Noodle <orders@noodle.example>', `Order ${when.slice(8, 10)}`, `Thanks!\nThe amount is €${amount} for your meal.`);
  meal('2026-11-28T20:00:00', '80.00');
  meal('2026-12-03T20:00:00', '20.50');
  meal('2026-12-10T20:00:00', '30.00');
  const row = w.watch('Add up my meals, warn me above €100');
  w.check();
  assert.equal(row[10], '2026-12 = €50.50 (2)');
  meal('2026-12-27T20:00:00', '55.00');
  w.check('2026-12-28T08:00:00');
  assert.match(w.sent[0].body, /^€105\.50 in December 2026, above your limit of €100\.00\./);
  meal('2026-12-30T20:00:00', '5.00');
  w.check('2027-01-01T08:00:00');
  assert.match(w.sent[0].body, /^December 2026: €110\.50, 4 emails\./);
  w.check('2027-01-02T08:00:00');
  assert.equal(w.sent.length, 0);
});

test('reading once a month, on a chosen day', () => {
  const w = world({ gemini: readBill });
  w.setup = BILL;
  bill(w, '2026-12-14T09:00:00', '45.20');
  w.watch('Tell me when my electricity bill changes', { 5: 20 });
  w.check();
  bill(w, '2027-01-14T09:00:00', '52.90');
  w.check('2027-01-15T08:00:00');
  w.check('2027-01-19T08:00:00');
  assert.equal(w.sent.length, 0);
  w.check('2027-01-20T08:00:00');
  assert.equal(w.sent.length, 1);
});

test('what the email does not say is refused', () => {
  const w = world({ gemini: () => ({ relevant: true, items: [{ label: 'Total', value: '€1.00' }], summary: '' }) });
  w.setup = BILL;
  bill(w, '2026-12-14T09:00:00', '45.20');
  const row = w.watch('Tell me when my electricity bill changes');
  w.check();
  assert.match(row[12], /"€1\.00" is not in the email/);
  assert.equal(row[10], '');
  assert.equal(w.sent.length, 0);
  // Said once, when it lasts
  w.check('2026-12-24T08:00:00');
  assert.equal(w.sent[0].subject, 'Vigimail: Vigimail has a problem');
  w.check('2026-12-25T08:00:00');
  assert.equal(w.sent.length, 0);
});

test('Gemini is down: the email waits, or the learned format answers', () => {
  const w = world({ gemini: readBill });
  w.setup = BILL;
  for (const month of ['10', '11', '12']) bill(w, `2026-${month}-14T09:00:00`, '45.20');
  w.watch('Tell me when my electricity bill changes');
  w.check();
  w.down = true;
  bill(w, '2027-01-14T09:00:00', '52.90');
  w.check('2027-01-15T08:00:00');
  assert.match(w.sent[0].body, /€45\.20 → €52\.90/);
});

test('amounts, private numbers and formulas', () => {
  const { run } = world({ gemini: readBill });
  const cases = { '0,99€': [0.99, 'EUR'], '1 234,56 €': [1234.56, 'EUR'], '$1,234.50': [1234.5, 'USD'], '23€99': [23.99, 'EUR'], '1.234,56 €': [1234.56, 'EUR'], '12 kWh': [12, 'kWh'], '-12,50 €': [-12.5, 'EUR'], 'CHF 45.10': [45.1, 'CHF'] };
  for (const [written, [value, unit]] of Object.entries(cases)) assert.deepEqual({ ...run.parseAmount_(written) }, { value, unit }, written);
  assert.equal(run.parseAmount_('12 December'), null);
  assert.equal(run.parseAmount_('Accepted'), null);
  const text = run.text_({ getPlainBody: () => 'Pay to FR76 3000 6000 0112 3456 7890 189 or 4111 1111 1111 1111, see https://a.example/x', getBody: () => '' });
  assert.equal(text, 'Pay to [IBAN] or [card], see');
  assert.equal(run.plain_('=IMPORTXML("x")'), '\'=IMPORTXML("x")');
  assert.equal(run.plain_(-3), -3);
});

test('a daily trigger, one only', () => {
  const w = world({ gemini: readBill });
  w.run.install();
  assert.equal(w.triggers.length, 1);
  w.run.stop();
  assert.equal(w.triggers.length, 0);
});
