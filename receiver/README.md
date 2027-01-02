# The receiver of the reports

This program runs on Cloudflare. It receives the [error and install reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports) of owners who allowed them. The source is here so that you can check what happens with them.

- It accepts only the fields on that page, each with a strict format. It throws away a report with anything else in it.
- It adds each report to totals per day. A random number, like a raffle ticket, shows us when faults come from the same printer. It says nothing about you. It deletes the number 90 days after its last report.
- For each different fault it keeps the log messages of one report. They arrive as numbers from the list [`messages.json`](../add-ons/m1d_report/messages.json), which has only texts of the software itself. A line of free text can't come in.
- It stores the reports without network addresses. Cloudflare sees the address when it delivers the message, and uses it to limit how many come in per minute.
- It keeps logs that an owner sends with [Send Logs](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports#send-logs) for 30 days, under a short code. It gives them to nobody, and the printer that sent them can delete them.
- It deletes totals after 365 days. The database is in the EU.
- Once a day it writes the totals to a private GitHub repository: one issue for each different fault, and one overview.

| File | What it is |
|---|---|
| `worker.js` | The program |
| `schema.sql` | The tables of the database |
| `settings.json` | The settings on Cloudflare |
| `tests/test.mjs` | The tests. They run on your own computer: `npm install miniflare@4`, then `node tests/test.mjs` |
