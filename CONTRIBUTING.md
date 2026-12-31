# How to help

You don't have to write code to help. M1D Unleashed has been tested on one printer, so the most useful thing you can send is how it works on yours.

## Send a report or an idea

[Open an issue](../../issues/new/choose) and choose a form:

- **Something is wrong:** something doesn't work as it should.
- **Another firmware or printer report:** your firmware isn't supported yet, or you want to say how something works on your printer.
- **Idea:** something that the printer could do better.

Before you send it, take out network addresses, serial numbers and passwords. If you found a security problem, please [report it privately](SECURITY.md).

## Change the code

1. Read the [developer guide](docs/developers.md), especially the rules for an add-on.
2. Keep a change small: fix one problem, or add one thing.
3. Run the tests. They need Python 3.9 or newer, no printer and no Sovol file:

       python3 tests/check_package.py
       python3 tests/test_installer.py
       python3 tests/test_get.py
       python3 tests/test_touchscreen.py
       python3 tests/test_update.py
       python3 tests/test_update_download.py
       python3 tests/test_pull_requests.py

4. Say if you tested it on a real printer or in a simulation. Both are fine, but the documentation has to say which.
5. Open a pull request. The same tests run there. [What happens next](#what-happens-with-a-pull-request)

`check_package.py` also compares each add-on with its checksum in `manifest.json`. After a change to an add-on, run `python3 tests/check_package.py --update` to write the new checksums.

## What happens with a pull request

1. GitHub runs the tests. If this is your first change here, I have to start them.
2. The pull request gets labels. `needs a printer test` means that the change affects what runs on the printer. `needs the owner` means that it affects the installer, the updater, the tests or the rules here.
3. AI may check the change for mistakes and security problems.
4. I read every change myself and decide. Nothing goes in automatically, because people's printers install these updates.
5. If it needs a printer test, I run it on an M1D first, so it can take a while. If you add commits after that, it needs another test.

## What can't go in

- Sovol's own files, programs or pictures. A patch that changes the file on someone's printer is fine.
- Values that you measured on your printer, as a default for everyone.
- Code with a licence that doesn't fit the [GPL version 3](LICENSE). If you use someone else's code, say so on the [licences page](docs/licences.md).
- Anything that sends data from the printer to someone else.

By contributing, you agree that your work is published under the licence of this repository. Please be friendly, and follow the [rules](CODE_OF_CONDUCT.md).
