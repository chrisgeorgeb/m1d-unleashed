# Touchscreen test

Opens the real pages from `touchscreen/screen/` in Chrome, with a simulated printer, and touches each link.

```
cd tests/touchscreen
npm ci
npm test
```

It needs Node.js 22 or newer and Chrome (`CHROME=/path/to/chrome` if it isn't found). It takes about 3 minutes on 4 cores and stops after 4.

It fails, with a list, if:

- a Back button doesn't return to the page that opened it, or Backs never end at the menu
- a page has no Back button, or a button of the menu opens the wrong page
- a page has an error, or asks for a file that doesn't exist
- fewer pages open than expected

It tests the printer at rest and in a print. `node links.mjs 240 paused` tests a paused print.

If a page uses something new from Qt, add it to `src/runtime.js`. If it needs a new answer from the printer, add it to `src/printer.js`.
