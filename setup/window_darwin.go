// This file may be distributed under the terms of the GNU GPLv3 license.
package main

/*
#cgo CFLAGS: -x objective-c -fobjc-arc
#cgo LDFLAGS: -framework Cocoa -framework WebKit
#include <stdlib.h>
void showWindow(const char *address, const char *title, int width, int height);
void endWindow(void);
*/
import "C"

// openWindow stays in the event loop of the Mac. The program ends in goWindowGone
func openWindow(at string) error {
	C.showWindow(C.CString(at), C.CString(title), width, height)
	return nil
}

func closeWindow() { C.endWindow() }

//export goMayClose
func goMayClose() C.int {
	if mayClose() {
		return 1
	}
	return 0
}

//export goWindowGone
func goWindowGone() { go quit() }
