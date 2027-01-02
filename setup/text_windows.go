// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"os"

	"golang.org/x/sys/windows"
)

// useTerminal connects this program to the terminal that started it. Windows doesn't do that for
// a program with a window. Input or output that goes to a file or another program stays as it is
func useTerminal() error {
	kind := func(f *os.File) uint32 {
		k, _ := windows.GetFileType(windows.Handle(f.Fd()))
		return k
	}
	given := func(f *os.File) bool {
		k := kind(f)
		return k == windows.FILE_TYPE_PIPE || k == windows.FILE_TYPE_DISK
	}
	in, out := given(os.Stdin), given(os.Stdout)
	if in && out {
		return nil
	}
	const parent = ^uintptr(0)
	if ok, _, err := windows.NewLazySystemDLL("kernel32.dll").NewProc("AttachConsole").Call(parent); ok == 0 && err != windows.ERROR_ACCESS_DENIED {
		return err
	}
	if !in {
		f, err := os.OpenFile("CONIN$", os.O_RDWR, 0)
		if err != nil {
			return err
		}
		os.Stdin = f
	}
	if !out {
		f, err := os.OpenFile("CONOUT$", os.O_RDWR, 0)
		if err != nil {
			return err
		}
		os.Stdout, os.Stderr = f, f
		// Colours need this. Without it, the text has none
		var mode uint32
		h := windows.Handle(f.Fd())
		if windows.GetConsoleMode(h, &mode) != nil || windows.SetConsoleMode(h, mode|windows.ENABLE_VIRTUAL_TERMINAL_PROCESSING) != nil {
			os.Setenv("NO_COLOR", "1")
		}
	}
	return nil
}
