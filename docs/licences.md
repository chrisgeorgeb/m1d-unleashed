# Licences

M1D Unleashed is free software under the [GNU General Public License, version 3](../LICENSE). You may use it, change it, and share it under the same licence. It comes without any warranty. It is an independent project, and Sovol doesn't make or support it.

It builds on the work of other people:

| Part | Comes from | Licence |
|---|---|---|
| The `.py` and `.cfg` files, the installer, the touchscreen pages, the documents | This project, except the lines of Sovol's macros, below | GPL version 3 |
| Klipper, which the `.py` files work with | [Klipper3d/klipper](https://github.com/Klipper3d/klipper) | GPL version 3. Not included |
| A few lines of `save_variables.py` in `everyday_options.py` | Klipper, Copyright (C) 2020 Dushyant Ahuja, 2016-2020 Kevin O'Connor | GPL version 3 |
| Moonraker, which `web_guard.py`, `m1d_update.py`, `m1d_report.py` and `simplyprint_reason.py` work with | [Arksine/moonraker](https://github.com/Arksine/moonraker) | GPL version 3. Not included |
| Motor noise cancelling: `changes.patch` and the other files in `add-ons/noise_cancelling/` | This project, made for [klipper-phase-correction](https://github.com/tetsu97/klipper-phase-correction) by tetsu97. The patch holds some of its lines | GPL version 3 |
| klipper-phase-correction 0.17.0 itself | tetsu97 | GPL version 3. Not included: the installer downloads it to your printer and changes it there |
| Sovol's changes to Klipper (`.py`) | Sovol | GPL version 3, according to most of the files that this package builds on. Not included |
| Sovol's macros (`Macro.cfg` and others) | Sovol | Sovol says that it will open-source them, and hasn't published a licence yet. [More](#sovols-macros) |
| Sovol's touchscreen program | Sovol | Not included |
| Go, golang.org/x/crypto and golang.org/x/sys, inside the [setup program](https://chrisgbrown.com/m1d-unleashed/setup-program) | [The Go Authors](https://go.dev/LICENSE) | BSD, text in `setup/LICENSE-go.txt` and in the program under "Licences" |
| go-webview2, inside the setup program for Windows | [John Chadwick and the Wails Project](https://github.com/wailsapp/go-webview2) | MIT, text in the same places |
| purego, inside the setup program for Linux | [The Ebitengine Authors](https://github.com/ebitengine/purego) | Apache 2.0, text in the same places |
| acorn and puppeteer-core, only for the touchscreen test | npm, listed in `tests/touchscreen/package-lock.json` | MIT and Apache 2.0. Not included |
| Barlow font, in the touchscreen, the Device page and the setup program | The Barlow Project Authors | SIL Open Font License 1.1, text in `touchscreen/screen/fonts/` and `setup/LICENSE-go.txt` |
| Lucide icons | Lucide contributors, partly from Feather | ISC and MIT, text in `touchscreen/screen/icons/` |
| Mainsail logo, on the button of the Device page that opens Mainsail | The [Mainsail project](https://github.com/mainsail-crew/mainsail) | GPL version 3, used unchanged. M1D Unleashed is not part of the Mainsail project |

## Sovol's touchscreen program

The new pages were written for this project, and run inside Sovol's screen program on your printer. The installer makes a second copy of that program there, with one line added. The program itself isn't part of this package.

## Sovol's macros

Some parts of M1D Unleashed are changed versions of Sovol's macros. These files contain lines of them, and say so at the top:

- `patches/Macro.cfg.patch`, with some of the lines around each change
- Macros in, for example, `faster_swap.cfg`, `load_preheat.cfg`, `print_start.cfg` and `backup_match.cfg`

These lines belong to Sovol. They are shared here because of what Sovol says about the M1D:

- "Fully Open-Source Hardware, Firmware & Software", on its [product page](https://www.sovol3d.com/products/sovol-m1d-3d-printer). The same page says that users will be able to "develop personalized modifications"
- "Sovol will open-source the Klipper-based firmware configurations", in its [press release](https://finance.yahoo.com/technology/articles/sovol-introduces-m1d-combining-multi-141500330.html)
- Klipper and Moonraker "will be released as open source", in its [M1D questions](https://wiki.sovol3d.com/en/M1D/Q&A)

Sovol also published the macros of an earlier printer, the [SV08](https://github.com/Sovol3d/SV08), under GPL version 3.

Sovol hasn't published a licence for the M1D macros yet, and hasn't reviewed this project. The GPL licence of M1D Unleashed covers the work that was done for this project. Sovol's own lines follow the licence that Sovol chooses. If you are from Sovol and want something changed, please [open an issue](../../../issues/new/choose).

## Names

The names Sovol, M1D and SovolSlicer belong to Sovol. SimplyPrint, Klipper, Mainsail and other names belong to their owners. They are only used here to say what M1D Unleashed works with.
