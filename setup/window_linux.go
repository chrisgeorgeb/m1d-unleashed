// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	_ "embed"
	"sync/atomic"

	"github.com/ebitengine/purego"
)

//go:embed icon.png
var iconPNG []byte

var linuxQuit atomic.Pointer[func()]

// openWindow uses the libraries that the computer has. The program has no link to them, so it also
// starts on a computer without them
func openWindow(at string) error {
	// WebKitGTK 4.x comes with GTK 3, and 6.0 with GTK 4
	for _, names := range [][3]string{
		{"libgtk-3.so.0", "libwebkit2gtk-4.1.so.0", "3"},
		{"libgtk-4.so.1", "libwebkitgtk-6.0.so.4", "4"},
		{"libgtk-3.so.0", "libwebkit2gtk-4.0.so.37", "3"},
	} {
		web, err := purego.Dlopen(names[1], purego.RTLD_NOW|purego.RTLD_GLOBAL)
		if err != nil {
			continue
		}
		gtk, err := purego.Dlopen(names[0], purego.RTLD_NOW|purego.RTLD_GLOBAL)
		if err != nil {
			continue
		}
		return gtkWindow(at, gtk, web, names[2] == "4")
	}
	return errNoWebView
}

func gtkWindow(at string, gtk, web uintptr, four bool) error {
	use := func(f any, name string) { purego.RegisterLibFunc(f, gtk, name) }
	// The programs of WebKit read this. Without it, the window stays empty with some graphics drivers
	var setenv func(name, value string, over int32) int32
	use(&setenv, "setenv")
	setenv("WEBKIT_DISABLE_DMABUF_RENDERER", "1", 0)

	var setName func(string)
	use(&setName, "g_set_prgname")
	setName("m1d-unleashed-setup")
	var newWindow func(int32) uintptr
	if four {
		var init func() int32
		use(&init, "gtk_init_check")
		if init() == 0 {
			return errNoWebView
		}
		var make func() uintptr
		use(&make, "gtk_window_new")
		newWindow = func(int32) uintptr { return make() }
	} else {
		var init func(argc, argv uintptr) int32
		use(&init, "gtk_init_check")
		if init(0, 0) == 0 {
			return errNoWebView
		}
		use(&newWindow, "gtk_window_new")
	}
	var (
		setTitle           func(uintptr, string)
		setSize            func(uintptr, int32, int32)
		settings           func() uintptr
		set                func(object uintptr, name string, value int32, end uintptr)
		connect            func(object uintptr, signal string, call, data, destroy uintptr, flags int32) uint64
		newView            func() uintptr
		load               func(uintptr, string)
		viewSettings       func(uintptr) uintptr
		setBackground      func(uintptr, *[4]float64)
		newLoop            func(uintptr, int32) uintptr
		runLoop, quitLoop  func(uintptr)
		present, setBefore func(uintptr)
		idle               func(call, data uintptr) uint32
	)
	use(&setTitle, "gtk_window_set_title")
	use(&setSize, "gtk_window_set_default_size")
	use(&settings, "gtk_settings_get_default")
	use(&set, "g_object_set")
	use(&connect, "g_signal_connect_data")
	use(&newLoop, "g_main_loop_new")
	use(&runLoop, "g_main_loop_run")
	use(&quitLoop, "g_main_loop_quit")
	use(&idle, "g_idle_add")
	use(&present, "gtk_window_present")
	purego.RegisterLibFunc(&newView, web, "webkit_web_view_new")
	purego.RegisterLibFunc(&load, web, "webkit_web_view_load_uri")
	purego.RegisterLibFunc(&viewSettings, web, "webkit_web_view_get_settings")
	purego.RegisterLibFunc(&setBackground, web, "webkit_web_view_set_background_color")

	set(settings(), "gtk-application-prefer-dark-theme", 1, 0)
	window, view, loop := newWindow(0), newView(), newLoop(0, 0)
	setTitle(window, title)
	setSize(window, width, height)
	if !four {
		icon(gtk, window)
	}
	if four {
		var child func(window, view uintptr)
		use(&child, "gtk_window_set_child")
		child(window, view)
		setBefore = present
	} else {
		var add func(window, view uintptr)
		use(&add, "gtk_container_add")
		add(window, view)
		use(&setBefore, "gtk_widget_show_all")
	}
	set(viewSettings(view), "enable-developer-extras", 0, 0)
	color := [4]float64{0x14 / 255., 0x17 / 255., 0x1a / 255., 1}
	if four { // GTK 4 has four single floats there
		var c func(uintptr, *[4]float32)
		purego.RegisterLibFunc(&c, web, "webkit_web_view_set_background_color")
		c(view, &[4]float32{0x14 / 255., 0x17 / 255., 0x1a / 255., 1})
	} else {
		setBackground(view, &color)
	}
	quit := purego.NewCallback(func(uintptr) uintptr { quitLoop(loop); return 0 })
	stop := func() { idle(quit, 0) } // from any thread
	linuxQuit.Store(&stop)
	// 1 means: the window stays
	onClose := purego.NewCallback(func(_, _, _ uintptr) uintptr {
		if mayClose() {
			quitLoop(loop)
		}
		return 1
	})
	if four {
		connect(window, "close-request", onClose, 0, 0, 0)
	} else {
		connect(window, "delete-event", onClose, 0, 0, 0)
	}
	load(view, at)
	setBefore(window)
	present(window)
	runLoop(loop)
	return nil
}

// icon gives the window its picture. GTK 4 takes it only from an installed theme
func icon(gtk, window uintptr) {
	var newLoader func() uintptr
	var write func(loader uintptr, data *byte, size uint64, fault uintptr) int32
	var end func(loader, fault uintptr) int32
	var picture func(loader uintptr) uintptr
	var set func(window, picture uintptr)
	for f, name := range map[any]string{&newLoader: "gdk_pixbuf_loader_new", &write: "gdk_pixbuf_loader_write", &end: "gdk_pixbuf_loader_close",
		&picture: "gdk_pixbuf_loader_get_pixbuf", &set: "gtk_window_set_icon"} {
		if _, err := purego.Dlsym(gtk, name); err != nil {
			return
		}
		purego.RegisterLibFunc(f, gtk, name)
	}
	l := newLoader()
	if write(l, &iconPNG[0], uint64(len(iconPNG)), 0) != 0 && end(l, 0) != 0 {
		set(window, picture(l))
	}
}

func closeWindow() {
	if stop := linuxQuit.Load(); stop != nil {
		(*stop)()
	}
}
