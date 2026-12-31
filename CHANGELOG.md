# Changes

Versions below 1.0 are betas. Version 1.0 will be the first full version. On the touchscreen, you see the words in bold.

## 0.1.4 Beta

**[Try the touchscreen in your browser](https://chrisgbrown.com/m1d-unleashed/simulator/)** · **[Project page](https://chrisgbrown.com/m1d-unleashed/)** · **[Wiki](https://chrisgbrown.com/m1d-unleashed/guides)**

### New

- **Self-Test checks the whole printer.** Boards, sensors, cameras, fans, axes and heaters, one after another.
- **Cold Pull cleans a partly blocked nozzle.** The printer cools the filament in the nozzle and pulls it out with the dirt.

### Better

- **Larger buttons for filament types and test lengths**
- After an interrupted update, Firmware Updates shows Install Again

### Fixed

- **A mistyped macro no longer counts as an error.** Only real errors of the printer are noted, and older wrong entries go out.
- Long titles no longer run under the buttons beside them, and pictures of files load more reliably

## 0.1.3 Beta

### New

- **34 filament types, and you can add your own.** In groups and with a search, and you can add makes too. A type of your own has its own loading temperature.
- **Last results of each calibration and test.** Each page also says what it is for and how long it takes
- **Snooze for maintenance reminders.** For 1 day, 3 days, 1 week or 1 month.

### Better

- **Toolhead Change Test with your own number of changes.** You also find it under Calibrate and in the Printing settings.
- The Machine Capability Test is now called Toolchange Swap Speed Test.
- Backup Spool tells types such as PLA and PLA Matte apart.

### Fixed

- **Back always returns to the page you came from**
- Messages from Sovol's screen program no longer cover the update page. During the update from 0.1.2, a message about a lost connection can still appear. You can ignore it

## 0.1.2 Beta

### New

- **Device page for SovolSlicer.** The camera, the print and all seven toolheads in the slicer, with the controls you use most.
- **A notice when there is a new version.** A blue dot on Settings, and one message while the printer is idle.

### Better

- **One page for all updates.** Sovol's firmware and M1D Unleashed are together on Firmware Updates.
- **Clearer Print Stats and Printer Stats.** Your last 10 prints with their time and filament, in metres and grams.
- Clearer setup program: you can see at once which boxes are ticked, and it says in plain words what you agree to.
- 30 makes of filament to choose from, the most common ones first
- The vibration test compares the damping too, and looks at X and Y together.

### Fixed

- **Updates start when the light has just changed.** Before, the page could say that the printer was operating

## 0.1.1 Beta

### Better

- **Clearer text on the update page**
- **Clearer names and messages in the firmware update**
- **The backup before a firmware update has more time**

## 0.1.0 Beta

First version, for Sovol firmware 1.8.6.

- A new touchscreen
- Faster tool changes, loading, homing and print start
- Checks for filament, blocked nozzles, heaters and objects on the bed
- Motor noise cancelling and a backup spool for multicolour prints
- Updates from the touchscreen, settings backup and a full uninstall
