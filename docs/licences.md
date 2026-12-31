# Licences

M1D Unleashed is free software under the [GNU General Public License, version 3](../LICENSE). You may use it, change it, and share it under the same licence. It comes without any warranty. It is an independent project, and Sovol doesn't make or support it.

It builds on the work of other people:

| Part | Comes from | Licence |
|---|---|---|
| The `.py` and `.cfg` files, the installer, the touchscreen pages, the documents | This project | GPL version 3 |
| Klipper, which the `.py` files work with | [Klipper3d/klipper](https://github.com/Klipper3d/klipper) | GPL version 3. Not included |
| A few lines of `save_variables.py` in `everyday_options.py` | Klipper, Copyright (C) 2020 Dushyant Ahuja, 2016-2020 Kevin O'Connor | GPL version 3 |
| Moonraker, which `web_guard.py`, `m1d_update.py`, `m1d_report.py` and `simplyprint_reason.py` work with | [Arksine/moonraker](https://github.com/Arksine/moonraker) | GPL version 3. Not included |
| Motor noise cancelling: `changes.patch` and the other files in `add-ons/noise_cancelling/` | This project, made for [klipper-phase-correction](https://github.com/tetsu97/klipper-phase-correction) by tetsu97. The patch holds some of its lines | GPL version 3 |
| klipper-phase-correction 0.17.0 itself | tetsu97 | GPL version 3. Not included: the installer downloads it to your printer and changes it there |
| Sovol's changes to Klipper (`.py`) | Sovol | GPL version 3, according to most of the files that this package builds on. Not included |
| Sovol's macros (`Macro.cfg` and others) | Sovol | Sovol's files come without a licence text. [More](#sovols-macros) |
| Sovol's touchscreen program | Sovol | Not included |
| Go and golang.org/x/crypto, inside the setup program | [The Go Authors](https://go.dev/LICENSE) | BSD, text in `setup/LICENSE-go.txt` and in the program under "Licences" |
| acorn and puppeteer-core, only for the touchscreen test | npm, listed in `tests/touchscreen/package-lock.json` | MIT and Apache 2.0. Not included |
| Barlow font, in the touchscreen and the Device page | The Barlow Project Authors | SIL Open Font License 1.1, text in `touchscreen/screen/fonts/` |
| Lucide icons | Lucide contributors, partly from Feather | ISC and MIT, text in `touchscreen/screen/icons/` |

## Sovol's touchscreen program

The new pages were written for this project, and run inside Sovol's screen program on your printer. The installer makes a second copy of that program there, with one line added. The program itself isn't part of this package.

## Sovol's macros

Some parts of M1D Unleashed are changed versions of Sovol's macros. These files contain lines of them, and say so at the top:

- `patches/Macro.cfg.patch`, with some of the lines around each change
- Macros in, for example, `faster_swap.cfg`, `load_preheat.cfg`, `print_start.cfg` and `backup_match.cfg`

This project treats them as GPL version 3, because they only work as part of Klipper. Sovol says in its [M1D questions](https://wiki.sovol3d.com/en/M1D/Q&A) that Klipper and Moonraker "will be released as open source". The macro files themselves come without a licence text, and Sovol has not confirmed this use.

## Names

The names Sovol, M1D and SovolSlicer belong to Sovol. SimplyPrint, Klipper, Mainsail and other names belong to their owners. They are only used here to say what M1D Unleashed works with.
