// The window. Each system has its own web view, and the window shows the page of main.go in it:
// WebView2 on Windows, WKWebView on a Mac, WebKitGTK on Linux. A computer without it gets a window
// of an installed Chrome, Chromium or Edge without an address bar, or else a tab in the browser.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

const (
	title         = "M1D Unleashed Setup"
	width, height = 960, 660
)

var errNoWebView = errors.New("this computer has no web view")

// mayClose is asked when the owner closes the window. In the middle of a job, the page asks first
func mayClose() bool {
	if !busy() {
		return true
	}
	mu.Lock()
	closing = true
	mu.Unlock()
	return false
}

// plainWindow shows the page in a browser that can leave out its address bar. It ends with the window
func plainWindow(at string) error {
	for _, program := range browsers() {
		program, err := exec.LookPath(program)
		if err != nil {
			continue
		}
		folder, err := os.MkdirTemp("", "m1d-unleashed-setup-")
		if err != nil {
			return err
		}
		defer removeLater(folder)
		// Its own folder, so that it is a program of its own and not one more window of an open browser
		if exec.Command(program, "--app="+at, "--user-data-dir="+folder, "--window-size=960,700",
			"--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync").Run() == nil {
			return nil
		}
	}
	return errNoWebView
}

func browsers() []string {
	switch runtime.GOOS {
	case "windows":
		var out []string
		for _, v := range []string{"ProgramFiles(x86)", "ProgramFiles", "LocalAppData"} {
			if d := os.Getenv(v); d != "" {
				out = append(out, filepath.Join(d, `Microsoft\Edge\Application\msedge.exe`), filepath.Join(d, `Google\Chrome\Application\chrome.exe`))
			}
		}
		return out
	case "linux":
		return []string{"chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "brave-browser"}
	}
	return nil
}
