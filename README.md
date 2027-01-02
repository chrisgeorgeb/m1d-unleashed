# M1D Unleashed

**Faster tool changes, a new touchscreen and a lot of small fixes for the Sovol M1D.**

**[Try the touchscreen in your browser](https://chrisgbrown.com/m1d-unleashed/simulator/)** · **[Project page](https://chrisgbrown.com/m1d-unleashed/)** · **[Wiki](https://chrisgbrown.com/m1d-unleashed/guides)**

The Sovol M1D is a great printer with seven toolheads, but every tool change takes about 14 seconds, and in a multicolour print you wait for hundreds of them. M1D Unleashed gets that down to under 5 seconds. It also gives the printer a completely new touchscreen, and helps you catch problems before they ruin a print.

It installs on top of Sovol's own firmware, keeps your calibration, and can be removed again with one command.

> [!CAUTION]
> **M1D Unleashed is a beta.** It has been tested on one printer so far: mine. You may find a fault that I haven't. Version 1.0 will be the first full version.

[![The new touchscreen during a print with seven toolheads](docs/pictures/printing.jpg)](https://chrisgbrown.com/m1d-unleashed/simulator/)

**[Install](#install)** · **[All enhancements](#all-enhancements)** · **[Before you install](#before-you-install)** · **[Help](#help)**

## Highlights

### [New touchscreen](https://chrisgbrown.com/m1d-unleashed/new-touchscreen)

- **[Clearer layout](https://chrisgbrown.com/m1d-unleashed/new-touchscreen#what-is-new)**<br>All seven toolheads are on the home page, with their filament, colour and temperature.
- **[Step-by-step help](https://chrisgbrown.com/m1d-unleashed/filament-loading#insert-new-filament)**<br>Animations and short steps show you what to do, what the printer is doing and how long is left.
- **[Clear messages](https://chrisgbrown.com/m1d-unleashed/clear-error-messages)**<br>If something goes wrong, the screen tells you what happened and what to do.
- **[Print details](https://chrisgbrown.com/m1d-unleashed/finish-time-and-print-control)**<br>See the layer, the finish time, the next toolhead and the filament that is still needed.
- **[Filament mapping](https://chrisgbrown.com/m1d-unleashed/print-setup)**<br>Compare the colours of a file with the filament you have loaded, and swap toolheads without slicing again.
- **[My Filaments](https://chrisgbrown.com/m1d-unleashed/new-touchscreen#my-filaments)**<br>Your own filament library: save your spools with their type, colour and weight.
- **[Bed mesh in 3D](https://chrisgbrown.com/m1d-unleashed/bed-mesh-and-print-preparation#see-the-bed-in-3d)**<br>See the shape of your bed. The printer stores a mesh for each bed temperature.

### [Faster tool changes](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes)

- **[Choose the speed](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#choose-the-tool-change-speed)**<br>Go from Sovol's 14 seconds down to 4.6, or set your own values.
- **[Checks on the move](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#where-the-time-goes)**<br>The printer checks its sensors while the carriage moves, so it doesn't have to stop for each check.
- **[Hours saved](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#how-it-was-timed)**<br>In a print with 800 tool changes, the fastest speed saves about two hours.
- **[Careful start](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#before-you-print-with-a-faster-speed)**<br>It starts at Sovol's speed, so you can test your printer before you turn it up.

### [Faster print start](https://chrisgbrown.com/m1d-unleashed/faster-print-start)

- **[Early bed heating](https://chrisgbrown.com/m1d-unleashed/faster-print-start#the-bed-heats-while-the-printer-homes)**<br>The bed heats as soon as the print starts, while the printer homes and cleans the nozzle.
- **[Several nozzles at once](https://chrisgbrown.com/m1d-unleashed/faster-print-start#toolheads-that-arrive-warm)**<br>The nozzles heat at the same time, so each toolhead is warm when the print needs it.
- **[Faster homing](https://chrisgbrown.com/m1d-unleashed/faster-homing)**<br>The printer moves quickly until the nozzle is close to the bed.

### [Faster filament loading and unloading](https://chrisgbrown.com/m1d-unleashed/filament-loading)

- **[Several toolheads in a row](https://chrisgbrown.com/m1d-unleashed/filament-loading#load-several-toolheads)**<br>Load or unload them one after another. Six loads take under 6 minutes with the shortcuts on, down from about 9.
- **[Heating on the way](https://chrisgbrown.com/m1d-unleashed/filament-loading#shortcuts)**<br>The nozzle heats while the printer moves into position. With the shortcuts on, the filament moves forward at the same time.
- **[Filament ready in the AFS](https://chrisgbrown.com/m1d-unleashed/filament-loading#shortcuts)**<br>The AFS can push new filament most of the way to the toolhead as soon as you insert it, so that the load is quicker. You switch this on in the settings.
- **[Guide for T0](https://chrisgbrown.com/m1d-unleashed/filament-loading#load-toolhead-0)**<br>An animation shows you how. Push the filament in, and one touch on Load does the rest.
- **[Quick Cancel](https://chrisgbrown.com/m1d-unleashed/filament-loading#load-several-toolheads)**<br>Cancel stops the load and switches the heat off straight away.

### Safer and quieter

- **[Heater cutoff](https://chrisgbrown.com/m1d-unleashed/heater-safety-cutoff)**<br>Adds software limits for the bed and nozzle temperatures. Firmware 1.8.6 has a potential safety fault, because its software doesn't enforce the maximum temperatures.
- **[Filament checks](https://chrisgbrown.com/m1d-unleashed/empty-spool-and-clog-check)**<br>The printer looks for an empty toolhead or a blocked nozzle at the start of a print, so you don't find a missing colour three hours later.
- **[Foreign Object Detection](https://chrisgbrown.com/m1d-unleashed/foreign-object-detection)**<br>The camera looks for objects on the bed and learns from your answers. It is off at first. It was tested with photos from one printer, and the question before a print in a simulation.
- **[Motor noise cancelling](https://chrisgbrown.com/m1d-unleashed/motor-noise-cancelling)**<br>Makes the X and Y motors quieter in slow moves, after a calibration of 5 minutes.

| | |
|---|---|
| ![Home page with seven spools](docs/pictures/home.jpg) | ![A paused print, with the steps to fix it](docs/pictures/print-paused.jpg) |
| ![Loading three toolheads one after another](docs/pictures/loading.jpg) | ![The Calibrate page](docs/pictures/calibrate.jpg) |

## How it was made

I wanted to make a few improvements and fix some annoyances and well, I went down a rabbit hole...

AI has helped code this, but with a huge amount of supervision, testing and UI design from me. I am a software developer and run a print farm, and therefore know a thing or two about wrangling 3D printers.

I get frustrated by bad UI, so I thought I would create the version of the software that I would want to use.

## Testing

Tested on one Sovol M1D with firmware 1.8.6:

- **Toolhead changes:** more than 3,000 at Fast, in prints and tests, with no failures. The average is 4.6 s. Changes to and from T0 are not counted.
- **Endurance:** 500 changes in a row passed, with T0 included. After them, the printer was 0.05 mm off when it homed again. 100 changes at Standard also passed, with an average of 14 s.
- **Self-Test:** seven of the eight tests passed. The Object Detection test has only run in a simulation.
- **Calibration:** all seven calibrations ran to the end.
- **Heater cutoff:** tested on the bed and all seven nozzles with a lowered limit. Each time, the control board shut the printer down when the heater went above it.

The [status list](https://chrisgbrown.com/m1d-unleashed/status-and-settings#status-of-each-upgrade) shows which features have only been tested in a simulation.

## Install

**You need** a Sovol M1D with firmware 1.8.6, on the same network as your computer, and not printing.

### The easy way: Windows, Mac or Linux

Download the setup program for your computer and open it. It finds your printer, checks that everything fits, and installs it for you. [Step by step, with pictures](https://chrisgbrown.com/m1d-unleashed/setup-program)

| Your computer | Setup program |
|---|---|
| Windows 10 or 11 | [Download for Windows](../../releases/latest/download/M1D-Unleashed-Setup.exe) |
| Mac | [Download for Mac](../../releases/latest/download/M1D-Unleashed-Setup-mac.zip) |
| Linux PC | [Download for Linux](../../releases/latest/download/M1D-Unleashed-Setup-linux-x86_64.tar.gz) |
| Raspberry Pi | [Download for Raspberry Pi](../../releases/latest/download/M1D-Unleashed-Setup-linux-arm64.tar.gz) |

**Windows and Mac show a warning the first time you open it.** They do this because the program isn't signed with a paid certificate. Only carry on if you downloaded it with one of these links. You can also [check the download](https://chrisgbrown.com/m1d-unleashed/setup-program#check-the-download) first.

- **Windows:** click **More info**, then **Run anyway**
- **Mac:** click **Done**, then go to **System Settings > Privacy & Security** and click **Open Anyway**

[How to open it, step by step](https://chrisgbrown.com/m1d-unleashed/setup-program#open-it)

### With one command

Run one line on your own computer. It finds your printer, or you type its IP address. Then it checks the firmware, asks before it installs, and does the rest.

**Mac, Linux and Raspberry Pi**, in a terminal:

    curl -fsSL https://raw.githubusercontent.com/chrisgeorgeb/m1d-unleashed/main/get.sh | bash

**Windows**, in PowerShell:

    irm https://raw.githubusercontent.com/chrisgeorgeb/m1d-unleashed/main/get.ps1 | iex

To do each step yourself, follow the [step by step guide](https://chrisgbrown.com/m1d-unleashed/install).

### Updates

When a new version comes out, it shows up on the touchscreen under Settings, System. **[Automatic updates](https://chrisgbrown.com/m1d-unleashed/update-from-touchscreen):** enabled by default and can be changed in the settings.

### Remove it

    cd ~/m1d-unleashed-state/package && python3 m1d.py uninstall --restart

The first install saves a copy of your original files. Uninstalling puts everything back the way it was, Sovol's screen included, and keeps your calibration. The setup program has a button for this too. [More about uninstalling](https://chrisgbrown.com/m1d-unleashed/uninstall)

## Before you install

- **Use it at your own risk.** This is a hobby project and Sovol doesn't support it. It could affect your warranty, and I can't take responsibility for any damage.
- **Stay with the printer for the first few prints**, and try a small one first. Do the [Initial Test](https://chrisgbrown.com/m1d-unleashed/install#first-tests) before you turn up the tool change speed.
- **It works with [firmware 1.8.6](https://chrisgbrown.com/m1d-unleashed/firmware-updates).** On any other version the installer stops and changes nothing. New versions of M1D Unleashed will keep supporting every firmware that is already on the list.
- **A firmware update from Sovol removes it.** Your settings are [backed up](https://chrisgbrown.com/m1d-unleashed/firmware-update-backup), and it [can go back on](https://chrisgbrown.com/m1d-unleashed/firmware-updates) once it supports the new firmware.
- **Some features have only been tested in a simulation so far.** The [status list](https://chrisgbrown.com/m1d-unleashed/status-and-settings#status-of-each-upgrade) shows which, and there is a list of [known limits](https://chrisgbrown.com/m1d-unleashed/known-limits).

## Error reports are your choice

The installer and the touchscreen ask you once if you allow anonymous error reports. They show me which faults happen on other printers, so that I can correct them. Nothing is sent unless you choose **Allow**, and everything works the same without it.

![The way of a report. 1: you choose No Thanks or Allow. 2: your printer collects versions, install results, errors and log messages as numbers. At most once a day, encrypted and never in a print, it sends them. 3: the receiver checks every field and adds it to totals, without your network address, and deletes them after 365 days. 4: once a day, a private repository gets one issue for each fault in the software, and one overview](docs/reports.svg)

- **[What is sent, and why](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports#what-is-in-a-report)**<br>Every field is listed with its reason. File names, pictures, G-code, network addresses and serial numbers are never sent.
- **[Change your answer](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports#your-choice)**<br>There is a switch on the touchscreen under Settings, System.
- **Check it yourself**<br>The source code of [the part on the printer](add-ons/m1d_report/m1d_report.py) and of [the receiver](receiver/README.md) is here.

## All enhancements

One install gives you all of this. Click a name for the details, pictures and settings.

A few things stay as Sovol has them until you switch them on: the [tool change speed](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#choose-the-tool-change-speed), the [quick bed mesh](https://chrisgbrown.com/m1d-unleashed/bed-mesh-and-print-preparation#how-the-quick-bed-mesh-works), the [new purge](https://chrisgbrown.com/m1d-unleashed/filament-purge#choose-how-the-toolheads-purge), the [nozzle fans](https://chrisgbrown.com/m1d-unleashed/quieter-nozzle-fans), [spaghetti detection](https://chrisgbrown.com/m1d-unleashed/spaghetti-detection) and [motor noise cancelling](https://chrisgbrown.com/m1d-unleashed/motor-noise-cancelling).

### Faster

| Feature | What it does | Why |
|---|---|---|
| [Faster tool changes](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes) | Four speeds, from Sovol's 14 seconds down to 4.6, or your own values | Most of the time in a multicolour print is spent changing tools |
| [Faster print start](https://chrisgbrown.com/m1d-unleashed/faster-print-start) | Heats the bed while homing, and warms the toolheads in advance | You wait less before the first layer |
| [Faster homing](https://chrisgbrown.com/m1d-unleashed/faster-homing) | Moves at full speed until it is close to the bed. The motors can stay on between jobs | You wait for homing before almost every job |
| [Quick bed mesh](https://chrisgbrown.com/m1d-unleashed/bed-mesh-and-print-preparation) | Checks a few lines, and only scans the whole bed if something has changed | 17 seconds instead of 55 when the bed is the same as last time |

### Filament

| Feature | What it does | Why |
|---|---|---|
| [Loading and unloading](https://chrisgbrown.com/m1d-unleashed/filament-loading) | Loads several toolheads in a row, shows every step, and stops at once when you cancel | Setting up seven colours takes a while |
| [Cold Pull](https://chrisgbrown.com/m1d-unleashed/cold-pull) | Cleans a partly blocked nozzle, step by step | You don't have to take the nozzle apart |
| [Backup spool](https://chrisgbrown.com/m1d-unleashed/backup-spool) | When a spool runs out, another toolhead with the same filament carries on. It works in multicolour prints too | A long print doesn't have to stop overnight |
| [Purge and wipe](https://chrisgbrown.com/m1d-unleashed/filament-purge) | Lets you choose between Sovol's purge and a new one in five short pushes with cooling | Purged filament can stick to the wipers or fall on the bed |
| [Filament checks](https://chrisgbrown.com/m1d-unleashed/empty-spool-and-clog-check) | Looks for an empty toolhead, a blocked nozzle and a spool that runs out during a tool change | One missing colour ruins the whole print |

### During a print

| Feature | What it does | Why |
|---|---|---|
| [Print in three steps](https://chrisgbrown.com/m1d-unleashed/print-setup) | Shows the file, compares its colours with the filament you have loaded, and lets you swap toolheads | With seven toolheads it is easy to print with the wrong colour |
| [Toolhead Standby](https://chrisgbrown.com/m1d-unleashed/toolhead-standby) | Heats each toolhead just before its turn, and keeps it cooler while it waits | A nozzle that waits hot can drip |
| [Finish time and adjustments](https://chrisgbrown.com/m1d-unleashed/finish-time-and-print-control) | Shows when the print will finish and how much filament each spool still needs. Pause at a layer, or change nozzle height and flow | The usual estimate ignores the tool changes |
| [Device page for the slicer](https://chrisgbrown.com/m1d-unleashed/device-page) | Shows the camera, the print and all seven toolheads in SovolSlicer. You can check the filaments and start a print from it. It fits a phone too | Mainsail is made for every printer, not for seven toolheads |
| [Skip objects](https://chrisgbrown.com/m1d-unleashed/skip-object) | Tap a failed object on a map of the bed, and the rest carries on | One failed part doesn't waste the whole plate |
| [Missing toolhead](https://chrisgbrown.com/m1d-unleashed/missing-toolhead) | Waits for a toolhead that isn't in its dock, or carries on if the print doesn't need it | Sovol's software stops every multicolour print, even if that toolhead isn't used |
| [Spaghetti detection](https://chrisgbrown.com/m1d-unleashed/spaghetti-detection) | Uses Sovol's camera check, but remembers your setting and wants several pictures to agree | Fewer false alarms |
| [Foreign Object Detection](https://chrisgbrown.com/m1d-unleashed/foreign-object-detection) | Looks at the bed before a print, asks you if it is clear, and learns from your answers | A forgotten part on the bed can damage the printer |
| [Pause and resume](https://chrisgbrown.com/m1d-unleashed/pause-resume-after-error) | Keeps the bed warm after an error, and finds the right height again before it carries on | You can finish the print instead of starting again |
| [Clear messages](https://chrisgbrown.com/m1d-unleashed/clear-error-messages) | Rewrites about 65 of Sovol's messages in plain words | You know what to do without searching for an error code |

### Calibration and tests

| Feature | What it does | Why |
|---|---|---|
| [First layer height check](https://chrisgbrown.com/m1d-unleashed/first-layer-height-check) | Spots a dirty nozzle when the printer sets its height, then cleans it and measures again | A speck of plastic on one nozzle makes every first layer too high |
| [Flow and pressure advance](https://chrisgbrown.com/m1d-unleashed/flow-and-pressure-advance-calibration) | Prints a small test straight from the touchscreen, and gives you the number for your slicer | You don't have to slice a test for each filament |
| [Toolhead Offsets](https://chrisgbrown.com/m1d-unleashed/toolhead-offsets) | Measures each nozzle 1, 3 or 5 times and compares the runs | One bit of plastic on a nozzle no longer shifts a colour unnoticed |
| [Toolhead Alignment Test](https://chrisgbrown.com/m1d-unleashed/toolhead-alignment-test) | Prints scales with each toolhead, reads them from one photo of your phone, and corrects the offsets if you agree | You see in plastic if the colours line up |
| [Input shaping](https://chrisgbrown.com/m1d-unleashed/input-shaper-vibration-test) | Measures vibration from 5 to 100 Hz, and lets you compare and go back | Sovol's test only looks from 35 to 45 Hz |
| [Self-Test](https://chrisgbrown.com/m1d-unleashed/self-test) | Checks boards, sensors, cameras, fans, axes and heaters one after another | You find the part that needs a look |
| [Toolhead Change Test](https://chrisgbrown.com/m1d-unleashed/toolhead-change-test) | Changes tools in a mixed order, as often as you like, and shows a result for each one | Try a faster speed before you trust it with a print |
| [Toolchange Swap Speed Test](https://chrisgbrown.com/m1d-unleashed/toolchange-swap-speed-test) | Raises the tool change speed step by step to find your printer's limit | Every printer is slightly different |
| [Acceleration test](https://chrisgbrown.com/m1d-unleashed/acceleration-limit-test) | Finds the acceleration at which X and Y start to lose steps | The printer can't notice lost steps by itself |

### Noise, safety and upkeep

| Feature | What it does | Why |
|---|---|---|
| [Nozzle fans](https://chrisgbrown.com/m1d-unleashed/quieter-nozzle-fans) | Measures how slowly each of the seven fans can safely run, then only uses the speed it needs | Sovol runs all of them at one speed as soon as a nozzle is warm |
| [Motor noise cancelling](https://chrisgbrown.com/m1d-unleashed/motor-noise-cancelling) | Measures the vibration of the X and Y motors and cancels most of it. Off until you calibrate it, which takes 5 minutes | The motors hum in slow moves |
| [Heater cutoff](https://chrisgbrown.com/m1d-unleashed/heater-safety-cutoff) | Sets a maximum temperature for the bed and each nozzle, and refuses to push filament through a cold nozzle | Firmware 1.8.6 has a potential safety fault: its software doesn't enforce the maximum temperatures |
| [Network protection](https://chrisgbrown.com/m1d-unleashed/network-protection) | Blocks commands from web pages that have nothing to do with your printer | A page open in your browser could otherwise control the printer |
| [Chamber heater](https://chrisgbrown.com/m1d-unleashed/chamber-heater) | For the M1D Advanced: shows the heater and its fans, and the time left until the chamber is warm | You see when the chamber is warm enough, and the print can wait for it |
| [Maintenance reminders](https://chrisgbrown.com/m1d-unleashed/maintenance-reminders) | Counts printing hours and tells you when to grease, clean or check something | Dry rails and dirty nozzles wear the printer and spoil prints |
| [Print Stats](https://chrisgbrown.com/m1d-unleashed/print-stats) | Keeps the tool change times, filament and results of your last prints | Shows if a faster setting saves time on your printer |
| [Settings backup](https://chrisgbrown.com/m1d-unleashed/firmware-update-backup) | Saves your settings on the printer and on a USB stick | A firmware update overwrites them |
| [Everyday options](https://chrisgbrown.com/m1d-unleashed/everyday-options) | Light timeout, automatic clean-up of old logs, and safer saving of settings | Less to do by hand |
| [Error reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports) | If you allow it, sends errors and install results, without anything that identifies you | Faults that happen on other printers can be found and corrected |
| ["Timer too close"](https://chrisgbrown.com/m1d-unleashed/timer-too-close) | Lets Klipper send its commands before it does anything else | Late commands leave these warnings in the log |
| [SimplyPrint](https://chrisgbrown.com/m1d-unleashed/simplyprint-pause-reason) | If you use SimplyPrint, its message also says why the print paused | Otherwise you only know that it paused |

There are also draft [slicer profiles](https://chrisgbrown.com/m1d-unleashed/slicer-profiles) for SovolSlicer.

## Help

- **Something isn't working, or you have a question:** start with [Help](SUPPORT.md).
- **You have an M1D and want to help:** a report of what works on your printer is the most useful thing you can send. [How to help](CONTRIBUTING.md)
- **You want to change a setting:** see [settings](https://chrisgbrown.com/m1d-unleashed/status-and-settings#change-a-setting) and the list of [macros](https://chrisgbrown.com/m1d-unleashed/macros).
- **You want to know how it works:** see the [developer guide](docs/developers.md) and the [list of changes](CHANGELOG.md).

M1D Unleashed is free and open source under the [GPL version 3](LICENSE). It builds on [Klipper](https://www.klipper3d.org) and on the work of other people, who are named on the [licences page](docs/licences.md). It only sends reports to me if you choose to, and the [privacy page](https://chrisgbrown.com/m1d-unleashed/privacy) has the details. Sovol, M1D and SovolSlicer are names of Sovol, and this project isn't connected with them.
