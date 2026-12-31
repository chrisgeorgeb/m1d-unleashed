// M1D Unleashed Setup: installs the package without a command line.
//
// It does what the install guide tells you to type: it signs in to the printer over SSH, copies
// the package that is inside this program, and runs the package's own installer, m1d.py.
// m1d.py decides everything about the printer: if the package fits, if a print is running, and
// what to put back after a fault.
//
// The window is a page in your browser. This program serves it, and only to this computer.
// The password stays in memory and is gone when the program ends.
//
// build.py makes package.tar.gz and the programs. test/window.mjs tests it on a pretend printer.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"bytes"
	"crypto/rand"
	"crypto/subtle"
	_ "embed"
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

//go:embed LICENSE-go.txt
var licence []byte

//go:embed package.tar.gz
var pack []byte

var (
	mu   sync.Mutex
	pr   = &printer{}
	seen = time.Now() // when the page asked for something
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

func openBrowser(at string) {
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
	p := &printer{address: q.Address, password: q.Password}
	if _, err := p.connect(); err != nil {
		return nil, err
	}
	mu.Lock()
	pr = p
	mu.Unlock()
	return map[string]string{"name": f.Name}, nil
}

func main() {
	only := flag.String("look", "", "for tests: look only at this address")
	flag.StringVar(&sshPort, "ssh", sshPort, "for tests: SSH port of the printer")
	flag.StringVar(&moonPort, "moonraker", moonPort, "for tests: Moonraker's port")
	quiet := flag.Bool("no-browser", false, "only print the address of the window")
	flag.Parse()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err == nil {
		err = readPackage()
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "STOPPED:", err)
		os.Exit(1)
	}
	b := make([]byte, 16)
	rand.Read(b)
	key, host := hex.EncodeToString(b), l.Addr().String()
	at := "http://" + host + "/#" + key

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
		w.Header().Set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
		w.Write(page)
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
		fmt.Println("The window is open")
		if *only != "" {
			return find([]string{*only}), nil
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
		return *now, nil
	})
	answer("/quit", func(io.Reader) (any, error) {
		if busy() {
			return nil, errors.New("The printer is still busy. Wait until it is ready.")
		}
		time.AfterFunc(300*time.Millisecond, quit)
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
			back := seen.After(left)
			mu.Unlock()
			if !back && !busy() {
				quit()
			}
		})
	})
	go func() { // a page that is gone without a word
		for {
			time.Sleep(20 * time.Second)
			mu.Lock()
			gone := time.Since(seen) > 5*time.Minute
			mu.Unlock()
			if gone && !busy() {
				quit()
			}
		}
	}()
	fmt.Println(at)
	if !*quiet {
		openBrowser(at)
	}
	http.Serve(l, nil)
}
