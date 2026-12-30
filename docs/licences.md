# Licences

M1D Unleashed is free software under the [GNU General Public License, version 3](../LICENSE). You may use it, change it and share it under the same licence. There is no warranty.

It builds on the work of other people:

| Part | Comes from | Licence |
|---|---|---|
| The `.py` and `.cfg` files, the installer, the touchscreen pages, the documents | this project | GPL version 3 |
| Klipper, which the `.py` files work with | [Klipper3d/klipper](https://github.com/Klipper3d/klipper) | GPL version 3. Not included |
| A few lines of `save_variables.py` in `everyday_options.py` | Klipper, Copyright (C) 2020 Dushyant Ahuja, 2016-2020 Kevin O'Connor | GPL version 3 |
| Moonraker, which `web_guard.py`, `m1d_update.py`, `m1d_report.py` and `simplyprint_reason.py` work with | [Arksine/moonraker](https://github.com/Arksine/moonraker) | GPL version 3. Not included |
| Motor noise cancelling: `changes.patch` and the other files in `add-ons/noise_cancelling/` | this project, made for [klipper-phase-correction](https://github.com/tetsu97/klipper-phase-correction) by tetsu97. The patch holds some of its lines | GPL version 3 |
| klipper-phase-correction 0.17.0 itself | tetsu97 | GPL version 3. Not included: the installer downloads it to your printer and changes it there |
| Sovol's changes to Klipper (`.py`) | Sovol | Most of the files this package builds on name the GPL version 3. Not included |
| Sovol's macros (`Macro.cfg` and others) | Sovol | The files name no licence. See below |
| Sovol's touchscreen program | Sovol | Not included |
| Go and golang.org/x/crypto, inside the setup program | [The Go Authors](https://go.dev/LICENSE) | BSD, text in `setup/LICENSE-go.txt` and in the program under "Licences" |
| Barlow font, in the touchscreen and the Device page | The Barlow Project Authors | SIL Open Font License 1.1, text in `touchscreen/screen/fonts/` |
| Lucide icons | Lucide contributors, partly from Feather | ISC and MIT, text in `touchscreen/screen/icons/` |

## Sovol's touchscreen program

The new pages were written for this project, and run inside Sovol's screen program on your printer. The installer makes a second copy of that program there, with one line added. The program itself isn't part of this package.

## Sovol's macros

Some files here contain lines of Sovol's macros, and say so at the top:

- `patches/Macro.cfg.patch`, with some of the lines around each change
- macros that are changed versions of Sovol's, for example in `faster_swap.cfg`, `load_preheat.cfg`, `print_start.cfg` and `backup_match.cfg`

This project treats them as GPL version 3, because they only work as part of Klipper. Sovol says in its [M1D questions](https://wiki.sovol3d.com/en/M1D/Q&A) that Klipper and Moonraker "will be released as open source". The macro files themselves don't name a licence, and Sovol has not confirmed this use.

## Names

Sovol, M1D and SovolSlicer are names of Sovol. SimplyPrint, Klipper and Mainsail belong to their owners. They are only used here to say what M1D Unleashed works with.
