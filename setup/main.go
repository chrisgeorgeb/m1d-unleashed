// M1D Unleashed Setup: installs the package without a command line.
//
// It does what the install guide tells you to type: it signs in to the printer over SSH, copies
// the newest package from GitHub, and runs the package's own installer, m1d.py.
// m1d.py decides everything about the printer: if the package fits, if a print is running, and
// what to put back after a fault.
//
// The window shows page.html, see window.go. This program serves the page, and only to this computer.
// The password stays in memory and is gone when the program ends.
//
// With -text it asks in the terminal instead, see text.go.
//
// build.py makes the programs. test/window.mjs and test/text.py test it on a pretend printer.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"bytes"
	"crypto/rand"
	"crypto/subtle"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/exec"
	"regexp"
	"runtime"
	"sync"
	"time"
)

//go:embed page.html
var page []byte

//go:embed scene.js
var scene []byte

//go:embed fonts/*.woff2
var fonts embed.FS

//go:embed LICENSE-go.txt
var licence []byte

var (
	mu   sync.Mutex
	pr   = &printer{}
	seen = time.Now() // when the page asked for something

	windowed bool                // the page is in our own window, not in a browser
	closing  bool                // the owner wants to close the window in the middle of a job
	refused  = map[string]bool{} // printers that refused the standard password
	greet    sync.Once
)

func current() *printer {
	mu.Lock()
	defer mu.Unlock()
	return pr
}

// quit takes the copied package off the printer first. m1d.py keeps what it needs itself
func quit() {
	current().leave()
	os.Exit(0)
}

// removeLater deletes the folder of a web view that has just stopped and may still hold its files
func removeLater(folder string) {
	for i := 0; i < 20 && os.RemoveAll(folder) != nil; i++ {
		time.Sleep(150 * time.Millisecond)
	}
}

// inBrowser shows the page in a tab of the browser, and ends the program when that is closed
func inBrowser(at string) {
	mu.Lock()
	windowed, seen = false, time.Now()
	mu.Unlock()
	openBrowser(at)
	for { // a page that is gone without a word
		time.Sleep(20 * time.Second)
		mu.Lock()
		gone := time.Since(seen) > 5*time.Minute
		mu.Unlock()
		if gone && !busy() {
			quit()
		}
	}
}

// Only these pages can be opened from the window
var pages = regexp.MustCompile(`^https://(chrisgbrown\.com|github\.com/chrisgeorgeb)/m1d-unleashed(/[A-Za-z0-9/_.-]*)?(#[a-z0-9-]*)?$`)

func openPage(r io.Reader) (any, error) {
	var q struct{ Page string }
	json.NewDecoder(r).Decode(&q)
	switch {
	case q.Page == "settings" && runtime.GOOS == "darwin":
		q.Page = "x-apple.systempreferences:com.apple.preference.security?Privacy_LocalNetwork"
	case !pages.MatchString(q.Page):
		return nil, errors.New("There is no such page.")
	}
	openBrowser(q.Page)
	return "ok", nil
}

func openBrowser(at string) {
	if at == "" {
		return
	}
	switch runtime.GOOS {
	case "windows":
		exec.Command("rundll32", "url.dll,FileProtocolHandler", at).Start()
	case "darwin":
		exec.Command("open", at).Start()
	default:
		fmt.Println("If your browser doesn't open, open this address yourself.")
		exec.Command("xdg-open", at).Start()
	}
}

var address = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9.-]{0,99}$`)

func signIn(r io.Reader) (any, error) {
	var q struct {
		Address, Password string
		Sure              bool
	}
	if json.NewDecoder(r).Decode(&q) != nil || !address.MatchString(q.Address) {
		return nil, errors.New("This is not an address. It has four numbers with dots between them.")
	}
	if busy() {
		return nil, errors.New("The printer is still busy with the last job.")
	}
	// The password only goes to a printer
	f := look(q.Address, 5*time.Second)
	if f == nil {
		return nil, errors.New("No printer answers at this address.")
	}
	if !f.M1D && !q.Sure {
		return map[string]any{"unsure": true}, nil
	}
	// Without a password: try the standard one, only on an M1D, and only until it was refused once
	first := q.Password == ""
	if first {
		mu.Lock()
		known := refused[q.Address]
		mu.Unlock()
		if !f.M1D || known {
			return map[string]any{"password": true, "name": f.Name}, nil
		}
		q.Password = standardPassword
	}
	p := &printer{address: q.Address, password: q.Password}
	if _, err := p.connect(); err != nil {
		if first && err == errRefused {
			mu.Lock()
			refused[q.Address] = true
			mu.Unlock()
			return map[string]any{"password": true, "name": f.Name}, nil
		}
		return nil, err
	}
	mu.Lock()
	pr = p
	mu.Unlock()
	return map[string]string{"name": f.Name}, nil
}

func init() { runtime.LockOSThread() } // a window belongs to the first thread

func main() {
	only := flag.String("look", "", "for tests: look only at this address")
	flag.StringVar(&sshPort, "ssh", sshPort, "for tests: SSH port of the printer")
	flag.StringVar(&moonPort, "moonraker", moonPort, "for tests: Moonraker's port")
	flag.StringVar(&releases, "from", releases, "for tests: where the releases are")
	flag.IntVar(&refuse, "refuse", 0, "for tests: so many searches are refused, as on a Mac that waits for an answer")
	quiet := flag.Bool("no-browser", false, "only print the address of the window")
	text := flag.Bool("text", false, "ask in the terminal, without a window. The address of the printer can come after it")
	flag.Parse()
	if *text {
		textStart(*only, flag.Arg(0))
	}
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		fmt.Fprintln(os.Stderr, "STOPPED:", err)
		os.Exit(1)
	}
	b := make([]byte, 16)
	rand.Read(b)
	key, host := hex.EncodeToString(b), l.Addr().String()
	at := "http://" + host + "/"
	if runtime.GOOS == "darwin" || refuse > 0 {
		at += "?mac"
	}
	at += "#" + key

	// Another page in the same browser must not be able to use this program: it doesn't know the
	// key, and can't use another name for this address either
	allowed := func(r *http.Request, given string) bool {
		return r.Host == host && r.Method == "POST" && subtle.ConstantTimeCompare([]byte(given), []byte(key)) == 1
	}
	answer := func(path string, f func(body io.Reader) (any, error)) {
		http.HandleFunc(path, func(w http.ResponseWriter, r *http.Request) {
			if !allowed(r, r.Header.Get("X-Key")) {
				http.Error(w, "no", 403)
				return
			}
			mu.Lock()
			seen = time.Now()
			mu.Unlock()
			greet.Do(func() { fmt.Println("The window is open") })
			// Windows loses the answer if a part of the question was not read
			body, _ := io.ReadAll(http.MaxBytesReader(w, r.Body, 10000))
			v, err := f(bytes.NewReader(body))
			w.Header().Set("Content-Type", "application/json")
			if err != nil {
				w.WriteHeader(400)
				v = map[string]string{"error": err.Error()}
			}
			json.NewEncoder(w).Encode(v)
		})
	}
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host || r.URL.Path != "/" {
			http.Error(w, "no", 404)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'self' 'unsafe-inline'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
		w.Write(page)
	})
	http.HandleFunc("/scene.js", func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host {
			http.Error(w, "no", 404)
			return
		}
		w.Header().Set("Content-Type", "text/javascript; charset=utf-8")
		w.Write(scene)
	})
	http.HandleFunc("/fonts/", func(w http.ResponseWriter, r *http.Request) {
		b, err := fonts.ReadFile(r.URL.Path[1:])
		if r.Host != host || err != nil {
			http.Error(w, "no", 404)
			return
		}
		w.Header().Set("Content-Type", "font/woff2")
		w.Write(b)
	})
	http.HandleFunc("/licences", func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host {
			http.Error(w, "no", 404)
			return
		}
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		fmt.Fprintf(w, "M1D Unleashed Setup is free software under the GNU General Public License, version 3, without any warranty.\nThe source and the full text are at https://github.com/chrisgeorgeb/m1d-unleashed\n\n%s", licence)
	})
	answer("/find", func(io.Reader) (any, error) {
		if *only != "" {
			return find([]string{*only}, nil), nil
		}
		return find(homeAddresses()), nil
	})
	answer("/signin", signIn)
	answer("/check", func(io.Reader) (any, error) {
		if busy() {
			return nil, errors.New("The printer is still busy with the last job.")
		}
		return check(current())
	})
	answer("/start", func(r io.Reader) (any, error) {
		var o order
		if err := json.NewDecoder(r).Decode(&o); err != nil {
			return nil, errors.New("There is no such job.")
		}
		return "ok", start(current(), o)
	})
	answer("/progress", func(io.Reader) (any, error) {
		jobMu.Lock()
		defer jobMu.Unlock()
		if now == nil {
			return nil, nil
		}
		mu.Lock()
		defer mu.Unlock()
		p := struct {
			job
			Closing bool `json:"closing"`
		}{*now, closing}
		closing = false
		return p, nil
	})
	answer("/open", openPage)
	answer("/quit", func(r io.Reader) (any, error) {
		var q struct{ Sure bool }
		json.NewDecoder(r).Decode(&q)
		if busy() && !q.Sure {
			return nil, errors.New("The printer is still busy. Wait until it is ready.")
		}
		time.AfterFunc(300*time.Millisecond, func() {
			mu.Lock()
			w := windowed
			mu.Unlock()
			if w {
				closeWindow()
			} else {
				quit()
			}
		})
		return "ok", nil
	})
	// The page was closed or loaded again. Only a page that is loaded again asks for more
	http.HandleFunc("/bye", func(w http.ResponseWriter, r *http.Request) {
		given, _ := io.ReadAll(io.LimitReader(r.Body, 100))
		if !allowed(r, string(given)) {
			http.Error(w, "no", 403)
			return
		}
		left := time.Now()
		time.AfterFunc(8*time.Second, func() {
			mu.Lock()
			back := seen.After(left) || windowed
			mu.Unlock()
			if !back && !busy() {
				quit()
			}
		})
	})
	go http.Serve(l, nil)
	fmt.Println(at)
	if *quiet {
		inBrowser("")
	}
	windowed = true
	if openWindow(at) == nil {
		quit()
	}
	fmt.Println("No web view here, so another program shows the page")
	windowed = false
	if plainWindow(at) != nil {
		inBrowser(at)
	}
	for busy() { // the window is closed, and the printer works on
		time.Sleep(time.Second)
	}
	quit()
}
