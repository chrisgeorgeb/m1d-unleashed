# Changes

Versions below 1.0 are betas. Version 1.0 will be the first full version. On the touchscreen, you see the words in bold.

## 0.1.14 Beta

### Better

- **Reports count only toolhead changes that really failed.** If the printer puts a toolhead back after another try, reports leave it out. Only tested in a simulation so far. [Reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports)
- **You are asked only once if the bed is clear.** Before a test, the camera still looks, and asks if it isn't sure. Only tested in a simulation so far. [Foreign Object Detection](https://chrisgbrown.com/m1d-unleashed/foreign-object-detection)
- **The speed test gives the last speed that passed.** The Toolchange Swap Speed Test no longer takes off a margin, and it skips one drive that it has already done. Only tested in a simulation so far. [Toolchange Swap Speed Test](https://chrisgbrown.com/m1d-unleashed/toolchange-swap-speed-test)
- **The Filament Selector Test finds the best speed of your AFS.** Your printer uses Sovol's 30 mm/s for the selector until you run the test and take its result. Only tested in a simulation so far. [Filament selector](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#the-filament-selector)
- **Self-Test goes on after a failed test.** You get the whole result in one go. After a failed movement, it first shows you what to look at, and waits for you. The Toolchange Swap Speed Test does the same. Only tested in a simulation so far. [Self-Test](https://chrisgbrown.com/m1d-unleashed/self-test#the-result)
- Motor noise cancelling no longer gives a false message about "can0" during toolhead changes. Only tested in a simulation so far. [Motor noise cancelling](https://chrisgbrown.com/m1d-unleashed/motor-noise-cancelling)
- Tests, print statistics and reports no longer count a note from motor noise cancelling as a command that came too late. Only tested in a simulation so far
- Foreign Object Detection keeps its eye for small things: answers about beds that it already sees as clear no longer change what it has learned. Only tested in a simulation so far
- If an update can't download the file that motor noise cancelling needs, it stops, and the version you have stays. Only tested in a simulation so far. [Motor noise cancelling](https://chrisgbrown.com/m1d-unleashed/motor-noise-cancelling)
- My Filaments has its own guide: add, use, change and remove a spool. [My Filaments](https://chrisgbrown.com/m1d-unleashed/new-touchscreen#my-filaments)

## 0.1.13 Beta

### New

- **Toolhead Standby: each toolhead heats just in time.** It is hot just before its turn and cooler while it waits, so less filament can drip. It is on at first. You can set the temperatures for each material, or switch it off, under Settings, Printing. Only tested in a simulation so far. [Toolhead Standby](https://chrisgbrown.com/m1d-unleashed/toolhead-standby)
- Sovol Firmware Updates can be switched off. The touchscreen then only updates M1D Unleashed. Only tested in a simulation so far. [Firmware updates](https://chrisgbrown.com/m1d-unleashed/firmware-updates#stay-on-the-firmware-you-have)
- The touchscreen offers the M1D Unleashed Initial Test once after the first install. In about 8 minutes, it shows that the printer is ready. Only tested in a simulation so far. [First tests](https://chrisgbrown.com/m1d-unleashed/install#first-tests)
- **Send Logs.** If something goes wrong, you can send us the log, and you get a code for it. You see first what is in it, and you can delete it again. Only tested in a simulation so far. [Reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports)
- The touchscreen tells you if the toolhead offsets changed without a calibration, and can put them back. Only tested in a simulation so far. [Toolhead Offsets](https://chrisgbrown.com/m1d-unleashed/toolhead-offsets#if-the-offsets-change-later)

### Better

- Foreign Object Detection: if the bed looks clear and nobody answers, the print starts after 2 minutes. The camera now looks from two heights. Only tested in a simulation so far. [Foreign Object Detection](https://chrisgbrown.com/m1d-unleashed/foreign-object-detection)
- **Faster Start: less waiting before a print.** Each nozzle heats while the printer homes and measures the bed, so it is hot when its step begins. You can switch it off. Only tested in a simulation so far. [Faster Start](https://chrisgbrown.com/m1d-unleashed/faster-print-start#faster-start)
- **The Toolchange Swap Speed Test stops at the Fast speed.** If a step fails, you get the fastest safe speed below it. Only tested in a simulation so far. [Toolchange Swap Speed Test](https://chrisgbrown.com/m1d-unleashed/toolchange-swap-speed-test)
- Timelapse parking: each toolhead goes to a place that it can reach. Only tested in a simulation so far. [Timelapse](https://chrisgbrown.com/m1d-unleashed/finish-time-and-print-control#timelapse-with-seven-toolheads)
- A test that you stop at the question about the bed shows as stopped, not as failed
- **Toolhead Alignment Test: one photo gives the result.** Scan the code on the touchscreen with your phone, and take a photo of the print. The photo goes to your printer only. Without a phone, all toolheads are now on one page. Only tested in a simulation so far. [Toolhead Alignment Test](https://chrisgbrown.com/m1d-unleashed/toolhead-alignment-test)
- Installing with one command is easier. Run it on your computer: it finds your printer, or takes its IP address, and asks before it changes anything. There is a line for Windows too. [Install](https://chrisgbrown.com/m1d-unleashed/install)
- The Toolhead Alignment Test heats the next toolhead just before its turn, and not minutes ahead. Only tested in a simulation so far
- Reports, if you allow them, leave out messages that Klipper writes without a fault. [Reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports)
- Reports have a random number, like a raffle ticket, which shows us when faults come from the same printer. It says nothing about you. You are asked once more if you allow reports. [What is in a report](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports#what-is-in-a-report)

## 0.1.12 Beta

### New

- **Support for the M1D Advanced.** Its chamber heater is on the touchscreen and the Device page: set one temperature, and the print starts when the chamber is warm. Only tested in a simulation so far. On an M1D without the heater, nothing changes. [Chamber heater](https://chrisgbrown.com/m1d-unleashed/chamber-heater)

### Better

- M1D Advanced: the print continues when the chamber heater switches off
- The Toolchange Swap Speed Test never drives faster than 11,000 mm/s² and 500 mm/s. [Toolchange Swap Speed Test](https://chrisgbrown.com/m1d-unleashed/toolchange-swap-speed-test)

## 0.1.11 Beta

### Better

- **A temperature fault names the part that was too hot.** You also see its limit and what to do. If the sensor is the likely cause, the message says so. Only tested in a simulation so far. [Heater cutoff](https://chrisgbrown.com/m1d-unleashed/heater-safety-cutoff)
- The Device page shows the same message only once in Messages

## 0.1.10 Beta

### New

- **Make your own colours for your spools.** Use the wheel, the sliders or a colour code. The Device page and the touchscreen share them. [Device page](https://chrisgbrown.com/m1d-unleashed/device-page)

### Better

- **Object detection: fewer false alarms in sunlight.** If the bed is close to the nozzles, it goes down to 60 mm first, so that the camera sees it well. It learns from the start again, because it has a new model. Only tested in a simulation and with photos. [Foreign Object Detection](https://chrisgbrown.com/m1d-unleashed/foreign-object-detection)
- Toolhead Offsets checks 3 or 5 runs more closely. The printer asks you sooner if the runs don't agree. The extra runs no longer push cold filament. Only tested in a simulation so far. [Toolhead Offsets](https://chrisgbrown.com/m1d-unleashed/toolhead-offsets)
- **Print Details shows the filament on each spool.** You also see the next toolhead and the changes left. The start steps are one touch away
- Buttons fill in 1000, 750, 500 or 250 g for a spool, and one Save counts for all toolheads
- A temperature is green only when it is close to its target, and light blue while it is too hot
- Touch a slider anywhere, and the value goes there
- During a print, Control opens the Toolheads page. What could disturb the print is grey

### Fixed

- **Fewer strings after a pause.** The filament is pulled back before the toolhead leaves the print and before it comes back. Only tested in a simulation so far. [Pause and resume](https://chrisgbrown.com/m1d-unleashed/pause-resume-after-error)
- **The time of a Standard tool change is now 14 seconds.** It comes from a test of 100 changes
- Pause at Layer takes the layer after the next one if the next one has just begun, instead of giving an error
- The fans keep the speed that you set until the printer has it
- The message about a fan that isn't turning names the fan, and closes when the fan turns again
- The result page of an update no longer covers the work of the printer

## 0.1.9 Beta

### New

- **Toolhead Offsets can measure 3 or 5 times.** The printer saves the middle value, and asks you if the runs don't agree. The first setting is still one run. Only tested in a simulation so far. [Toolhead Offsets](https://chrisgbrown.com/m1d-unleashed/toolhead-offsets)
- **A test print shows if the toolheads line up.** Touch the lines that meet, and the touchscreen can correct the offsets. [Toolhead Alignment Test](https://chrisgbrown.com/m1d-unleashed/toolhead-alignment-test)
- **The Device page works on your phone.** Open it in the browser and put it on the home screen. It works in your home network. Not tested on a real phone yet. [On your phone](https://chrisgbrown.com/m1d-unleashed/device-page#on-your-phone)

### Better

- The time left of a complete calibration no longer goes up when the tests begin

### Fixed

- Self-Test shows no error message for fans that aren't fitted

## 0.1.8 Beta

### Better

- **See what is new before you update.** The arrow on both rows of Firmware Updates opens the release notes
- **An update shows its progress and the time left.** When it is done, you see what is new in the version. The update to this version still uses the page of your present version
- **Reports go out sooner, if you allow them.** The first one is sent a minute or two after you choose Allow, and one after each update. It is still at most one message a day, with the same contents. [Reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports#when-it-sends)
- **The Device page finds files and colours faster.** Files has a search and dots for the colours, History has totals, and Messages say what to do. While the axes aren't homed, there is a button for it. [Device page](https://chrisgbrown.com/m1d-unleashed/device-page)
- A run of several calibrations shows a more exact time left, also while the printer software restarts
- The time left and the finish time stand together on every page, and the step is beside the percentage
- The question about error reports comes only after an update that you confirm with OK. The setting explains it too, under Settings, System
- The setup program has its own window, with the same look on Windows, Mac and Linux. It connects to your printer by itself, and shows which version is on it and what is new. [Setup program](https://chrisgbrown.com/m1d-unleashed/setup-program)

### Fixed

- **The question about error reports stays open.** It could close by itself at the first touch
- Cancel on "Clean the Nozzles" goes back at once
- On a Mac, the setup program waits until you allow it to find your printer

## 0.1.7 Beta

### New

- `HEAD_CHANGE_SPEED SEAT=SOVOL` seats the toolheads with Sovol's slower push at the Fast speed. It takes about a second more per change, and is off at first. [Seat the toolheads more slowly](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#seat-the-toolheads-more-slowly)

### Better

- **Calibrations change tools at Sovol's speed.** Toolhead Offsets, Input Shaping and the other measurements use Standard, whatever speed you chose. Your speed comes back when they end. [Tool change speed](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#during-a-calibration)

### Fixed

- **Toolhead Offsets shows a better time left.** It includes the slower tool changes, and is right in the first run too
- The small drawing on Home shows the toolhead that is measured during Toolhead Offsets
- Error reports also recognise a Sovol firmware number with several parts
- If you uninstall M1D Unleashed and install it again, your touchscreen choices and filament brands come back too

## 0.1.6 Beta

### New

- **You can send error reports, if you want.** The installers and the touchscreen ask you once. The question shows what is sent and why, and nothing is sent without your yes. [Reports](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports)

### Better

- **Toolhead Offsets shows every step and the time left.** A list shows which toolheads are measured, and which one is next.
- **The Device page checks the filaments before a print.** It has the same three steps as the touchscreen. It also has the reason of a pause, Skip Objects, the settings of the print and your earlier prints. [Device page](https://chrisgbrown.com/m1d-unleashed/device-page)
- The setup program always installs the newest version. It downloads the version from GitHub and checks it, so you only need the program once. [Setup program](https://chrisgbrown.com/m1d-unleashed/setup-program)
- Moving pictures show how to clean the nozzles
- The time left and the finish time look the same on all pages
- X Carriage Alignment shows a list of its parts
- While the printer homes, the screen says which axis it is

### Fixed

- **Move goes to the real ends of the X axis.** T0 goes further to the left, and T1 to T6 further to the right.
- **Spaghetti detection waits for its start height.** It no longer looks at the bed while the printer cleans and purges before layer 1. [Spaghetti detection](https://chrisgbrown.com/m1d-unleashed/spaghetti-detection)
- During a print, you can't change the filament of a toolhead by mistake. The remaining filament can still be corrected, and a pause opens the rest

## 0.1.5 Beta

M1D Unleashed is a free set of upgrades for the Sovol M1D. It goes on top of Sovol's own firmware, keeps your calibration, and can be removed again.

[![The new touchscreen during a print with seven toolheads](docs/pictures/printing.jpg)](https://chrisgbrown.com/m1d-unleashed/simulator/)

**[Try the touchscreen in your browser](https://chrisgbrown.com/m1d-unleashed/simulator/)** · **[Project page](https://chrisgbrown.com/m1d-unleashed/)** · **[Wiki](https://chrisgbrown.com/m1d-unleashed/guides)**

**This is a beta.** It has been tested on one printer so far: mine. You may find a fault that I haven't, so stay with the printer for the first few prints.

### Highlights

#### [New touchscreen](https://chrisgbrown.com/m1d-unleashed/new-touchscreen)

- __[Clearer layout](https://chrisgbrown.com/m1d-unleashed/new-touchscreen#what-is-new)__<br>All seven toolheads are on the home page, with their filament, colour and temperature.
- __[Step-by-step help](https://chrisgbrown.com/m1d-unleashed/filament-loading#insert-new-filament)__<br>Animations and short steps show you what to do, what the printer is doing and how long is left.
- __[Clear messages](https://chrisgbrown.com/m1d-unleashed/clear-error-messages)__<br>If something goes wrong, the screen tells you what happened and what to do.
- __[Print details](https://chrisgbrown.com/m1d-unleashed/finish-time-and-print-control)__<br>See the layer, the finish time, the next toolhead and the filament that is still needed.
- __[Filament mapping](https://chrisgbrown.com/m1d-unleashed/print-setup)__<br>Compare the colours of a file with the filament you have loaded, and swap toolheads without slicing again.
- __[My Filaments](https://chrisgbrown.com/m1d-unleashed/new-touchscreen#what-is-new)__<br>A library of your spools with their type, colour and weight.
- __[Bed mesh in 3D](https://chrisgbrown.com/m1d-unleashed/bed-mesh-and-print-preparation#see-the-bed-in-3d)__<br>See the shape of your bed. The printer stores a mesh for each bed temperature.

#### [Faster tool changes](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes)

- __[Choose the speed](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#choose-the-tool-change-speed)__<br>Go from Sovol's 14 seconds down to 4.6, or set your own values.
- __[Checks on the move](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#where-the-time-goes)__<br>The printer checks its sensors while the carriage moves, so it doesn't have to stop for each check.
- __[Hours saved](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#how-it-was-timed)__<br>In a print with 800 tool changes, the fastest speed saves about two hours.
- __[Careful start](https://chrisgbrown.com/m1d-unleashed/faster-tool-changes#before-you-print-with-a-faster-speed)__<br>It starts at Sovol's speed, so you can test your printer before you turn it up.

#### [Faster print start](https://chrisgbrown.com/m1d-unleashed/faster-print-start)

- __[Early bed heating](https://chrisgbrown.com/m1d-unleashed/faster-print-start#the-bed-heats-while-the-printer-homes)__<br>The bed heats as soon as the print starts, while the printer homes and cleans the nozzle.
- __[Several nozzles at once](https://chrisgbrown.com/m1d-unleashed/faster-print-start#toolheads-that-arrive-warm)__<br>The nozzles heat at the same time, so each toolhead is warm when the print needs it.
- __[Faster homing](https://chrisgbrown.com/m1d-unleashed/faster-homing)__<br>The printer moves quickly until the nozzle is close to the bed.

#### [Faster filament loading and unloading](https://chrisgbrown.com/m1d-unleashed/filament-loading)

- __[Several toolheads in a row](https://chrisgbrown.com/m1d-unleashed/filament-loading#load-several-toolheads)__<br>Load or unload them one after another. Six loads take under 6 minutes with the shortcuts on, down from about 9.
- __[Heating on the way](https://chrisgbrown.com/m1d-unleashed/filament-loading#shortcuts)__<br>The nozzle heats while the printer moves into position. With the shortcuts on, the filament moves forward at the same time.
- __[Filament ready in the AFS](https://chrisgbrown.com/m1d-unleashed/filament-loading#shortcuts)__<br>The AFS can push new filament most of the way to the toolhead as soon as you insert it, so that the load is quicker. You switch this on in the settings.
- __[Guide for T0](https://chrisgbrown.com/m1d-unleashed/filament-loading#load-toolhead-0)__<br>An animation shows you how. Push the filament in, and one touch on Load does the rest.
- __[Quick Cancel](https://chrisgbrown.com/m1d-unleashed/filament-loading#load-several-toolheads)__<br>Cancel stops the load and switches the heat off straight away.

#### Safer and quieter

- __[Heater cutoff](https://chrisgbrown.com/m1d-unleashed/heater-safety-cutoff)__<br>Adds software limits for the bed and nozzle temperatures. Firmware 1.8.6 has a potential safety fault, because its software doesn't enforce the maximum temperatures.
- __[Filament checks](https://chrisgbrown.com/m1d-unleashed/empty-spool-and-clog-check)__<br>The printer looks for an empty toolhead or a blocked nozzle at the start of a print, so you don't find a missing colour three hours later.
- __[Foreign Object Detection](https://chrisgbrown.com/m1d-unleashed/foreign-object-detection)__<br>The camera looks for objects on the bed and learns from your answers. It is off at first, and has only been tested in a simulation and with photos.
- __[Motor noise cancelling](https://chrisgbrown.com/m1d-unleashed/motor-noise-cancelling)__<br>Makes the X and Y motors quieter in slow moves, after a calibration of 5 minutes.

See [all enhancements](README.md#all-enhancements), and why each of them is there.

### Install

You need a Sovol M1D with firmware 1.8.6. Download the setup program for Windows, Mac or Linux from the files below, and open it. It finds your printer and checks that everything fits. [Step by step, with pictures](https://chrisgbrown.com/m1d-unleashed/setup-program)

### Good to know

- You install it at your own risk. Sovol doesn't support it, and it could affect your warranty
- Some parts have only been tested in a simulation. The [status list](https://chrisgbrown.com/m1d-unleashed/status-and-settings#status-of-each-upgrade) shows which, and these are the [known limits](https://chrisgbrown.com/m1d-unleashed/known-limits)
- A firmware update from Sovol removes it. It [can go back on](https://chrisgbrown.com/m1d-unleashed/firmware-updates) once it supports the new firmware

### Found a fault?

[Tell me what happened](SUPPORT.md), and it can be fixed for everyone.

### New

- **Setup programs for Windows, Mac and Linux.** Download the one for your computer from the files below. [Setup program](https://chrisgbrown.com/m1d-unleashed/setup-program)
- **Self-Test and Cold Pull, from version 0.1.4.** They check the whole printer, and clean a partly blocked nozzle. [Self-Test](https://chrisgbrown.com/m1d-unleashed/self-test), [Cold Pull](https://chrisgbrown.com/m1d-unleashed/cold-pull)

## 0.1.4 Beta

### New

- **Self-Test checks the whole printer.** Boards, sensors, cameras, fans, axes and heaters, one after another. [Self-Test](https://chrisgbrown.com/m1d-unleashed/self-test)
- **Cold Pull cleans a partly blocked nozzle.** The printer cools the filament in the nozzle and pulls it out with the dirt. [Cold Pull](https://chrisgbrown.com/m1d-unleashed/cold-pull)

### Better

- **Larger buttons for filament types and test lengths**
- After an interrupted update, Firmware Updates shows Install Again

### Fixed

- **A mistyped macro no longer counts as an error.** Only real errors of the printer are noted, and older wrong entries go out. [Error notes](https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports)
- Long titles no longer run under the buttons beside them, and pictures of files load more reliably

## 0.1.3 Beta

### New

- **34 filament types, and you can add your own.** In groups and with a search, and you can add makes too. A type of your own has its own loading temperature. [Filament types](https://chrisgbrown.com/m1d-unleashed/filament-loading#filament-types-and-makes)
- **Last results of each calibration and test.** Each page also says what it is for and how long it takes
- **Snooze for maintenance reminders.** For 1 day, 3 days, 1 week or 1 month. [Maintenance](https://chrisgbrown.com/m1d-unleashed/maintenance-reminders)

### Better

- **Toolhead Change Test with your own number of changes.** You also find it under Calibrate and in the Printing settings. [Toolhead Change Test](https://chrisgbrown.com/m1d-unleashed/toolhead-change-test)
- The Machine Capability Test is now called Toolchange Swap Speed Test. [Toolchange Swap Speed Test](https://chrisgbrown.com/m1d-unleashed/toolchange-swap-speed-test)
- Backup Spool tells types such as PLA and PLA Matte apart. [Backup spool](https://chrisgbrown.com/m1d-unleashed/backup-spool)

### Fixed

- **Back always returns to the page you came from**
- Messages from Sovol's screen program no longer cover the update page. During the update from 0.1.2, a message about a lost connection can still appear. You can ignore it

## 0.1.2 Beta

### New

- **Device page for SovolSlicer.** The camera, the print and all seven toolheads in the slicer, with the controls you use most. [Device page](https://chrisgbrown.com/m1d-unleashed/device-page)
- **A notice when there is a new version.** A blue dot on Settings, and one message while the printer is idle. [Updates](https://chrisgbrown.com/m1d-unleashed/update-from-touchscreen)

### Better

- **One page for all updates.** Sovol's firmware and M1D Unleashed are together on Firmware Updates. [Updates](https://chrisgbrown.com/m1d-unleashed/update-from-touchscreen)
- **Clearer Print Stats and Printer Stats.** Your last 10 prints with their time and filament, in metres and grams. [Print Stats](https://chrisgbrown.com/m1d-unleashed/print-stats)
- Clearer setup program: you can see at once which boxes are ticked, and it says in plain words what you agree to. [Setup program](https://chrisgbrown.com/m1d-unleashed/setup-program)
- 30 makes of filament to choose from, the most common ones first
- The vibration test compares the damping too, and looks at X and Y together. [Input shaping](https://chrisgbrown.com/m1d-unleashed/input-shaper-vibration-test)

### Fixed

- **Updates start when the light has just changed.** Before, the page could say that the printer was operating

## 0.1.1 Beta

### Better

- **Clearer text on the update page**
- **Clearer names and messages in the firmware update**
- **The backup before a firmware update has more time**

## 0.1.0 Beta

First version, for Sovol firmware 1.8.6.

### New

- A completely new touchscreen
- Faster tool changes, with a choice of speed
- Quicker filament loading, several toolheads in a row
- Quicker homing and print start
- Checks for an empty toolhead, a blocked nozzle and an empty spool
- Foreign Object Detection that learns from your answers. Off at first
- Software limits for the bed and nozzle temperatures
- Backup spool that also works in multicolour prints
- Motor noise cancelling for X and Y
- Tests for the tool changes, the vibration and the fans
- Updates from the touchscreen
- Settings backup on the printer and on a USB stick
- Comes back by itself after a firmware update by Sovol
- Notes about errors and usage, if you agree. They stay on your printer
- Backup of your files at the first install, and a full uninstall
- Setup program for Windows, Mac and Linux
- Draft slicer profiles for SovolSlicer

The [status list](https://chrisgbrown.com/m1d-unleashed/status-and-settings#status-of-each-upgrade) shows how each part was tested.
