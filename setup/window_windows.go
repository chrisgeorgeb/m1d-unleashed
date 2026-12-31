// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"os"
	"sync/atomic"
	"syscall"
	"unsafe"

	"github.com/wailsapp/go-webview2/pkg/edge"
	"github.com/wailsapp/go-webview2/webviewloader"
	"golang.org/x/sys/windows"
)

var (
	user32   = windows.NewLazySystemDLL("user32.dll")
	dwmapi   = windows.NewLazySystemDLL("dwmapi.dll")
	gdi32    = windows.NewLazySystemDLL("gdi32.dll")
	handle   atomic.Uintptr
	mustQuit atomic.Bool
)

const (
	wmDestroy, wmMove, wmSize, wmSetFocus, wmClose = 0x02, 0x03, 0x05, 0x07, 0x10
	wmGetMinMaxInfo                                = 0x24
	overlapped                                     = 0x00CF0000 // a normal window
)

type windowClass struct {
	size, style                        uint32
	proc                               uintptr
	classExtra, windowExtra            int32
	instance, icon, cursor, background uintptr
	menu, name                         *uint16
	iconSmall                          uintptr
}

type message struct {
	window         uintptr
	message        uint32
	wParam, lParam uintptr
	time           uint32
	x, y           int32
	private        uint32
}

func call(name string, args ...uintptr) uintptr {
	r, _, _ := user32.NewProc(name).Call(args...)
	return r
}

func openWindow(at string) error {
	if v, err := webviewloader.GetAvailableCoreWebView2BrowserVersionString(""); err != nil || v == "" {
		return errNoWebView
	}
	folder, err := os.MkdirTemp("", "m1d-unleashed-setup-")
	if err != nil {
		return err
	}
	defer removeLater(folder)

	dpi := call("GetDpiForSystem")
	if dpi == 0 {
		dpi = 96
	}
	view := edge.NewChromium()
	view.DataPath = folder
	view.SetGlobalPermission(edge.CoreWebView2PermissionStateDeny)
	// The library ends the program after this. The page goes on in the browser instead
	view.SetErrorCallback(func(error) {
		if h := handle.Swap(0); h != 0 {
			call("ShowWindow", h, 0)
		}
		inBrowser(at)
	})
	ready := false
	var instance windows.Handle
	windows.GetModuleHandleEx(0, nil, &instance)
	big, _, _ := user32.NewProc("LoadImageW").Call(uintptr(instance), uintptr(unsafe.Pointer(text("APP"))), 1, 0, 0, 0x40)
	small, _, _ := user32.NewProc("LoadImageW").Call(uintptr(instance), uintptr(unsafe.Pointer(text("APP"))), 1, 16*dpi/96, 16*dpi/96, 0)
	arrow := call("LoadCursorW", 0, 32512)
	dark, _, _ := gdi32.NewProc("CreateSolidBrush").Call(0x1a1714) // #14171a
	proc := syscall.NewCallback(func(window, message, w, l uintptr) uintptr {
		switch message {
		case wmClose:
			if mustQuit.Load() || mayClose() {
				call("DestroyWindow", window)
			}
			return 0
		case wmDestroy:
			call("PostQuitMessage", 0)
			return 0
		case wmGetMinMaxInfo:
			// The fourth point of the structure at l is the smallest size
			least := (*[10]int32)(*(*unsafe.Pointer)(unsafe.Pointer(&l)))
			least[6], least[7] = int32(720*dpi/96), int32(520*dpi/96)
			return 0
		}
		if ready {
			switch message {
			case wmSize:
				view.Resize()
			case wmMove:
				view.NotifyParentWindowPositionChanged()
			case wmSetFocus:
				view.Focus()
			}
		}
		return call("DefWindowProcW", window, message, w, l)
	})
	class := windowClass{proc: proc, instance: uintptr(instance), icon: big, iconSmall: small, cursor: arrow, background: dark, name: text("M1DUnleashedSetup")}
	class.size = uint32(unsafe.Sizeof(class))
	call("RegisterClassExW", uintptr(unsafe.Pointer(&class)))
	w, h := width*dpi/96, (height+32)*dpi/96
	if m := call("GetSystemMetrics", 1); h > m-60 { // a low screen, with room for the taskbar
		h = m - 60
	}
	x, y := (call("GetSystemMetrics", 0)-w)/2, (call("GetSystemMetrics", 1)-h)/2
	window := call("CreateWindowExW", 0, uintptr(unsafe.Pointer(class.name)), uintptr(unsafe.Pointer(text(title))), overlapped, x, y, w, h, 0, 0, uintptr(instance), 0)
	if window == 0 {
		return errNoWebView
	}
	handle.Store(window)
	yes := int32(1)
	dwmapi.NewProc("DwmSetWindowAttribute").Call(window, 20, uintptr(unsafe.Pointer(&yes)), 4) // a dark title bar
	call("ShowWindow", window, 5)
	call("UpdateWindow", window)
	view.Embed(window)
	if s, err := view.GetSettings(); err == nil {
		s.PutAreDefaultContextMenusEnabled(false)
		s.PutAreDevToolsEnabled(false)
		s.PutIsStatusBarEnabled(false)
		s.PutIsZoomControlEnabled(false)
	}
	view.SetBackgroundColour(0x14, 0x17, 0x1a, 255)
	ready = true
	view.Resize()
	view.Navigate(at)
	view.Focus()
	if mustQuit.Load() {
		return nil
	}
	var m message
	for int32(call("GetMessageW", uintptr(unsafe.Pointer(&m)), 0, 0, 0)) > 0 {
		call("TranslateMessage", uintptr(unsafe.Pointer(&m)))
		call("DispatchMessageW", uintptr(unsafe.Pointer(&m)))
	}
	return nil
}

func closeWindow() {
	mustQuit.Store(true)
	if h := handle.Load(); h != 0 {
		call("PostMessageW", h, wmClose, 0, 0)
	}
}

func text(s string) *uint16 {
	p, _ := windows.UTF16PtrFromString(s)
	return p
}
