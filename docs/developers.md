# How the package works

| Path | What it is |
|---|---|
| `m1d.py` | The installer. Python 3.9 or newer, nothing else needed |
| `get.sh`, `get.ps1` | On a computer: download the setup program and start it in the terminal. `get.sh` on the printer: downloads the newest release and runs the installer |
| `manifest.json` | The add-ons, their order, kind and checksums |
| `add-ons/NAME/` | One add-on: a `.cfg` and, for some, a `.py` for `klippy/extras` |
| `patches/Macro.cfg.patch` | The package's changes inside Sovol's macros |
| `sovol-versions/` | Fingerprints of each Sovol firmware the package fits |
| `touchscreen/` | The new touchscreen pages, with their own installer |
| `slicer-profiles/` | Draft profiles for SovolSlicer |
| `setup/` | The [setup program](https://chrisgbrown.com/m1d-unleashed/setup-program) for Windows, Mac and Linux. It downloads the newest release. `python3 setup/build.py` makes it, with Go |
| `tests/` | Tests of both installers on a pretend printer, and a check of the package's files |
| `.github/` | Automatic tests, releases, labels for [pull requests](../CONTRIBUTING.md#what-happens-with-a-pull-request), and the forms for issues |

## Rules the installer keeps

- It works everything out first, then writes. Any failure while writing puts all files back.
- Sovol's files aren't in this package. The patch is applied to the owner's own copy. Each part names its section and must match it exactly.
- A macro's fingerprint leaves out comments, empty lines and spaces at line ends. In `_global_var` it leaves out the values too, since owners change those.
- The backup in `original/` is only written once, and read back before the first change. A new one goes beside it.
- Files that can hold a password (`moonraker.conf`) are never copied into the backup.
- The uninstall takes the patch out of the current `Macro.cfg`. It never puts an older Sovol file over a newer one.
- `Macro.cfg` includes its own parts (`macro_parts.cfg`), so it still works if Sovol's startup check puts the factory `printer.cfg` back.
- The include line stands above the `SAVE_CONFIG` block. Below it, that startup check would restore the factory file.

## A new Sovol firmware

`.github/workflows/sovol-firmware.yml` looks once a day for new firmware. If there is one, it downloads it, compares it with the fingerprints, runs the installer tests on Sovol's new files and opens an issue. By hand: `python3 tools/sovol_firmware.py look`, then `get FILE` and `compare FILE FOLDER`. The comparison also writes the file for step 2.

1. Compare the changed macros and files with the ones in the add-ons, and adapt the add-ons.
2. Add a file for it in `sovol-versions/`. A printer fits if each item matches one of the known versions.
3. Run the tests, then try it on a printer.
4. The release gets a file `firmware.json` with the numbers from `sovol-versions/`. The touchscreen reads it to say if a version fits. A release never drops a firmware: the workflow compares this file with the last release and stops. If a part can't work on an older firmware, leave that part out there.

After Sovol's update, `m1d-firmware.service` puts the upgrades back. Its `.path` unit watches the file list of Sovol's package, and its `.timer` looks once an hour. `m1d.py` installs and removes these units.

The touchscreen has its own check: the checksums of Sovol's program and main page in `touchscreen/install.py`.

## Rules for an add-on

- Nothing after a digit in a command name: Klipper reads `_X_T0_Y` as `_X_T0`.
- Test both forms of a tool change, `T1` and `_T_INNER T=1 MAP=0`. SovolSlicer writes the second when it sends a print itself. `MAP=0` means the number is already the real toolhead.
- An add-on that was once installed by hand under another file name has `old_name` in the manifest. The installer then takes the old file out.
- `backup_match` stays last. It wraps `PAUSE`, `M104`, `M109` and `_T_INNER`, and parked timelapses depend on how.
- Some add-ons list the Sovol files and macros only they need under `uses`. A change in one of those does not stop owners who left that add-on out.
- An add-on that can't run without another one has `requires`. The installer brings that one along, or leaves both out.
- An add-on with its own copy of a macro is named in the build's `COPIES`. The build stops if the copy no longer matches.
- No attribute called `stats` in a `.py`: Klipper calls everything with that name once a second, and stops if it isn't its own kind. The build refuses it.
- Use `register_command` only at start-up. Klipper wraps a command once more each time it is registered, and too many layers stop Klipper. At run time, change the entry in `gcode.ready_gcode_handlers` instead.
- Do slow work while Klipper loads the add-on. Once Klipper is ready, the boards are waiting for commands.
- Whatever an add-on changes outside its own files goes in the manifest, through `MORE` and `VARIABLES` in the build. Then the installer does it, and the uninstall takes it back and checks it:

  | Name | What it is for |
  |---|---|
  | `to` | A file that belongs in another folder, such as Moonraker's components |
  | `moonraker` | A section for `moonraker.conf` |
  | `needs` | The checksum of someone else's file it was made for |
  | `needs_text` | Text that must be in someone else's file |
  | `services_off` | A service to switch off. How it was before is remembered |
  | `save_config` | Measured values in `printer.cfg` that it replaced. The old ones come back, unless someone measured again |
  | `variables` | The package's values in `saved_variables.cfg` |
  | `fetch` | Someone else's software that the printer downloads: the address, the checksum of each file, and which files of ours change it. Only the changes are in this package |
  | `saved`, `forget` | Its own files in the config folder. `saved` ones come back after a new install |

- A part for Moonraker has no `.cfg`. It goes to its folder with `to`, and gets its section with `moonraker`.
- A measured value from one printer never goes in as a default. Switch that part off instead, and document how to find the value.

## Error and install reports

- `reports` in `manifest.json` has the number of the question for the owner (`text`) and the address that gets the reports. They must be the same as `TEXT` and `ENDPOINT` in `m1d_report.py`. Without an address nobody is asked, and nothing is kept.
- Raise `text`, `TEXT`, and `reportsText` in `setup/release.go` together when the question or the content of a report changes. Every earlier yes then counts as no, until the owner is asked again.
- No answer may be chosen for the owner, and both buttons look the same.
- A new field needs a format in `FIELDS`, the same in `receiver/worker.js`, and a line with its reason on the [page for owners](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports). Put the receiver in place before the release.
- `messages.json` is made when the package is built, from the texts in the source code.
- The [receiver](../receiver/README.md) runs on Cloudflare.

## Tests

| Command | What it tests |
|---|---|
| `python3 tests/check_package.py` | Links, checksums, Python, and that nothing private is in |
| `python3 tests/test_installer.py` | Install, check, undo and uninstall, with 48 cases: a second run, a full disk, a failed start of Klipper, a changed Sovol file, a firmware update |
| `python3 tests/test_noise_cancelling.py` | The real download of the motor noise cancelling, with our changes on it. With a copy of Klipper it also builds and loads it |
| `python3 tests/test_get.py` | `get.sh`: a good, a damaged and a missing download |
| `python3 tests/test_touchscreen.py` | The same for the touchscreen installer, and the return to Sovol's own screen |
| `npm ci && npm test` in `tests/touchscreen/` | Every page and link of the touchscreen in Chrome, with a simulated printer. Needs Node.js 22 or newer |
| `python3 tests/test_update.py` | The [update from the touchscreen](https://chrisgbrown.com/m1d-unleashed/update-from-touchscreen), with a stand-in for GitHub: damaged files, a failed start, a power cut |
| `python3 tests/test_reports.py` | The [error and install reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports): what goes in, that nothing private does, the owner's choice, and that nothing is sent without a yes |
| `npm install miniflare@4`, then `node tests/test.mjs` in `receiver/` | The receiver: what it refuses, its limits, that it has the same formats as the printer, and the issues it makes, with a stand-in for GitHub |
| `python3 tests/test_update_download.py` | What that update refuses: other addresses, wrong sizes, wrong checksums, strange archives |
| `node setup/test/window.mjs` | The setup program in Chrome, with the real installer on a pretend printer: a wrong password, a running print, a lost network, the wait for the permission on a Mac, install, update, backup, uninstall. Needs Go and `npm install puppeteer-core` in `setup/` |
| `python3 tests/test_pull_requests.py` | Which labels a pull request gets, and that no workflow gives a stranger's code more than reading |
| `python3 setup/test/start.py PROGRAM` | That a finished setup program starts and opens its own window. GitHub runs it on Windows, macOS and Linux |
| `python3 setup/test/text.py` | The setup in a terminal, started with `get.sh`: all questions, with the real installer on a pretend printer. With a finished program as `PROGRAM`, it only tests that the line starts it. GitHub runs that with `get.ps1` on Windows too |

The ones in `tests/` run on made-up files that only have the places the installer looks for (`tests/pretend_sovol.py`). GitHub runs them after each change, with Python 3.9 and 3.13. They don't test the add-ons themselves.

To test with the real files of a printer too:

    python3 tests/test_installer.py SOVOL_FILES

`SOVOL_FILES` holds `config/` (a copy of `/home/sovol/patch/config` from a printer) and `klippy/`. They are Sovol's, so they aren't included.

## A release

1. Set the version in `manifest.json`, and write what changed in `CHANGELOG.md`, grouped as **New**, **Better** and **Fixed**. Each line starts with a few words in bold, and can go on with an explanation, links and pictures. The release page shows all of it. The touchscreen shows only the words in bold: 1 to 5 lines of up to 60 characters. Versions below 1.0 get the word Beta in the title.
2. On GitHub, open [Actions](../../../actions/workflows/release.yml), **Release**, and choose **Run workflow**. It runs the tests, packs the files, unpacks and tests them again, and makes a **draft** release with the package, the setup programs and `SHA256SUMS`.
3. Read the draft. Its title starts with NOT READY until all 7 files are there. If something is wrong, correct it in the repository and run the workflow again: it replaces the draft.
4. Publish the draft by hand. That makes the tag, and GitHub then locks the files. A correction needs a new version. Don't mark it as a pre-release, because printers only look for the latest full release.
