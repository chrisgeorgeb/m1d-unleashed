// The same setup in a terminal: get.sh and get.ps1 start it with -text. It asks one thing at a
// time, and does nothing that the window doesn't do.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"os/signal"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"golang.org/x/term"
)

var (
	typed    *bufio.Reader
	colours  bool
	terminal *term.State // as it was before the password
)

func colour(code, s string) string {
	if !colours {
		return s
	}
	return "\x1b[" + code + "m" + s + "\x1b[0m"
}
func bold(s string) string   { return colour("1", s) }
func yellow(s string) string { return colour("1;33", s) }
func head(s string)          { fmt.Println("\n" + bold(s)) }
func good(s string)          { fmt.Println("  " + colour("32", "✓") + " " + s) }
func bad(s string)           { fmt.Println("  " + colour("1;31", "✗ "+s)) }

// leaveNow takes the copied package off the printer and ends the program
func leaveNow(code int) {
	current().leave()
	os.Exit(code)
}

// answer reads one line. Without a keyboard there is no answer, so nothing more is done
func answer(question string) string {
	fmt.Print("\n" + question + " ")
	s, err := typed.ReadString('\n')
	if err != nil && s == "" {
		fmt.Println("\nNo answer, so this stops here.")
		leaveNow(1)
	}
	s = strings.TrimSpace(s)
	if l := strings.ToLower(s); l == "q" || l == "quit" || l == "exit" {
		leaveNow(0)
	}
	return s
}

// yes asks until the answer is clear
func yes(question string) bool {
	for {
		switch strings.ToLower(answer(question + " (y/n)")) {
		case "y", "yes":
			return true
		case "n", "no":
			return false
		}
	}
}

func secret(question string) string {
	in := int(os.Stdin.Fd())
	if !term.IsTerminal(in) {
		return answer(question)
	}
	fmt.Print("\n" + question + " ")
	b, err := term.ReadPassword(in)
	fmt.Println()
	if err != nil {
		leaveNow(1)
	}
	return string(b)
}

// waiting shows that the program works, until the function that it returns is called
func waiting(what string) func() {
	if !colours {
		fmt.Println("  " + what + "...")
		return func() {}
	}
	stop, ended := make(chan bool), make(chan bool)
	go func() {
		for i := 0; ; i++ {
			fmt.Printf("\r  %s %s ", yellow([]string{"|", "/", "-", "\\"}[i%4]), what)
			select {
			case <-stop:
				fmt.Print("\r\x1b[K")
				close(ended)
				return
			case <-time.After(120 * time.Millisecond):
			}
		}
	}()
	var once sync.Once
	return func() { once.Do(func() { close(stop); <-ended }) }
}

func named(version string) string {
	if strings.HasPrefix(version, "0.") {
		return version + " Beta"
	}
	return version
}

var stoppedLine = regexp.MustCompile(`STOPPED[^:]*: ([\s\S]*)`)

func reason(text, otherwise string) string {
	if m := stoppedLine.FindStringSubmatch(text); m != nil && m[1] != "" {
		return strings.ToUpper(m[1][:1]) + strings.TrimSpace(m[1][1:])
	}
	return otherwise
}

func textMode(look func() search, address string) {
	typed = bufio.NewReader(os.Stdin)
	colours = term.IsTerminal(int(os.Stdout.Fd())) && os.Getenv("NO_COLOR") == "" && os.Getenv("TERM") != "dumb"
	terminal, _ = term.GetState(int(os.Stdin.Fd()))
	interrupt := make(chan os.Signal, 1)
	signal.Notify(interrupt, os.Interrupt, syscall.SIGTERM)
	go func() {
		<-interrupt
		if terminal != nil {
			term.Restore(int(os.Stdin.Fd()), terminal)
		}
		fmt.Println()
		if busy() {
			fmt.Println("The printer finishes by itself. Run this again to see the result.")
			os.Exit(1)
		}
		leaveNow(1)
	}()

	fmt.Println("\n" + yellow("M1D Unleashed Setup"))
	for !signedIn(look, address) {
		address = ""
	}
	for checkAndChoose() {
	}
	leaveNow(0)
}

// signedIn is true when the printer let us in. False: choose again
func signedIn(look func() search, address string) bool {
	if address == "" {
		address = choose(look)
	}
	sure, password := false, ""
	for {
		ended := waiting("Connecting to " + address)
		q, _ := json.Marshal(map[string]any{"address": address, "password": password, "sure": sure})
		v, err := signIn(strings.NewReader(string(q)))
		ended()
		if err != nil {
			bad(err.Error())
			if err != errRefused {
				return false
			}
		}
		if m, _ := v.(map[string]any); m["unsure"] == true {
			fmt.Println("  This doesn't look like a Sovol M1D, and the upgrades are only for the M1D.")
			if !yes("Is it an M1D?") {
				return false
			}
			sure = true
			continue
		} else if err == nil && m["password"] != true {
			good("Connected to " + address)
			return true
		}
		if err == nil {
			head("The printer needs its password")
			fmt.Println("  It is the password of the user sovol on the printer, not your Wi-Fi password.")
			fmt.Println("  Nothing shows while you type.")
		}
		if password = secret("Password:"); password == "" {
			return false
		}
	}
}

func choose(look func() search) string {
	told := false
	for {
		ended := waiting("Looking for your printer")
		s := look()
		ended()
		if s.Blocked {
			if !told {
				head("Allow the local network on your Mac")
				fmt.Println("  Your Mac asks if this program may find devices on your network. Click Allow.")
				fmt.Println("  No question? Open System Settings, Privacy & Security, Local Network.")
			}
			told = true
			time.Sleep(2 * time.Second)
			continue
		}
		question := "Press Enter to look again, or type the printer's IP address:"
		if len(s.Printers) == 0 {
			head("No printer found")
			fmt.Println("  Is it on, and on the same network as this computer?")
			fmt.Println("  The touchscreen shows its IP address, with the Wi-Fi settings.")
		} else {
			head("Printers on your network")
			for i, p := range s.Printers {
				what := "Another printer"
				if p.M1D {
					what = "Sovol M1D"
				}
				fmt.Printf("  %s  %-16s %-15s %s\n", yellow(strconv.Itoa(i+1)), what, p.Address, p.Name)
			}
			question = "Type a number or an IP address, or r to look again:"
			if s.Printers[0].M1D && (len(s.Printers) == 1 || !s.Printers[1].M1D) {
				question = "Press Enter for 1, type another IP address, or r to look again:"
			}
		}
		for {
			a := answer(question)
			if a == "" && len(s.Printers) == 0 || a == "r" {
				break
			}
			if a == "" && strings.HasPrefix(question, "Press Enter for 1") {
				a = "1"
			}
			if n, err := strconv.Atoi(a); err == nil {
				if n >= 1 && n <= len(s.Printers) {
					return s.Printers[n-1].Address
				}
				continue
			}
			if a != "" {
				return a
			}
		}
	}
}

// checkAndChoose is true when the printer must be checked again
func checkAndChoose() bool {
	ended := waiting("Checking your printer. Nothing is changed yet")
	s, err := check(current())
	ended()
	if err != nil {
		bad(err.Error())
		answer("Press Enter to try again, or type q to close:")
		return true
	}
	again := s.Installed == s.Package
	switch {
	case !s.OK:
		head("It can't be installed now")
		bad(reason(s.Text, "The check failed."))
		fmt.Println("  Nothing was changed.")
		if answer("Press Enter to check again, type d for the details, or q to close:") == "d" {
			fmt.Println("\n" + s.Text)
			answer("Press Enter to check again, or type q to close:")
		}
		return true
	case s.Newer:
		head("Your printer has a newer version")
		fmt.Println("  Version " + named(s.Installed) + " is on the printer, and the newest on GitHub is " + named(s.Package) + ".")
		return others(s, false)
	case again:
		head("M1D Unleashed is up to date")
		good("Version " + named(s.Installed) + " is on your printer.")
		return others(s, true)
	case s.Installed != "":
		head("Update M1D Unleashed from " + named(s.Installed) + " to " + named(s.Package))
		for _, x := range s.News {
			fmt.Println("  - " + x)
		}
	default:
		head("Ready to install M1D Unleashed " + named(s.Package))
		good("It fits your printer and its firmware.")
		good("Your calibration stays, and you can go back to Sovol's files at any time.")
	}
	return install(s)
}

func others(s *checked, again bool) bool {
	fmt.Println()
	if again {
		fmt.Println("  " + yellow("1") + "  Install again, if something is missing or doesn't work")
	}
	fmt.Println("  " + yellow("2") + "  Back up your settings")
	fmt.Println("  " + yellow("3") + "  Uninstall M1D Unleashed")
	for {
		switch a := answer("Type a number, or press Enter to close:"); {
		case a == "":
			return false
		case a == "1" && again:
			return install(s)
		case a == "2":
			return work(order{Job: "backup"})
		case a == "3":
			head("Uninstall M1D Unleashed")
			fmt.Println("  The printer goes back to Sovol's own software and screen. Your calibration stays.")
			fmt.Println("  If you install it again later, set the loaded toolheads again.")
			if !yes("Uninstall it?") {
				return false
			}
			return work(order{Job: "remove"})
		}
	}
}

func install(s *checked) bool {
	fmt.Println("\n  It changes the software on your printer and can affect the warranty.")
	fmt.Println("  Sovol doesn't make or support it.")
	if !yes(bold("Install it at your own risk?")) {
		fmt.Println("  Nothing was changed.")
		return false
	}
	o := order{Job: "install"}
	if s.Address != "" && s.Reports == "" {
		to := s.Address
		if u, err := url.Parse(s.Address); err == nil {
			to = u.Hostname()
		}
		head("Help improve by allowing anonymous error reporting")
		fmt.Println("  This is optional. Everything works the same without it.")
		fmt.Println("  - Sends error codes, version numbers, and if it is installed and in use.")
		fmt.Println("  - Never sends names, files, pictures or passwords.")
		fmt.Println("  - At most once a day, to " + to + ".")
		fmt.Println("  Details: https://chrisgbrown.com/m1d-unleashed/error-and-usage-reports")
		fmt.Println("  Change your answer on the touchscreen, under Settings, System.")
		o.Reports = map[bool]string{true: "on", false: "off"}[yes("Allow it?")]
	}
	return work(o)
}

var stages = []struct {
	what string
	done *regexp.Regexp
}{
	{"Put the upgrades in place", regexp.MustCompile(`(?m)^Version .* is in place`)},
	{"Restart the printer's software", regexp.MustCompile(`(?m)^Klipper started without errors`)},
	{"Install the new touchscreen", nil},
}

func work(o order) bool {
	title := map[string]string{"install": "Installing", "remove": "Uninstalling", "backup": "Backing up your settings"}[o.Job]
	head(title)
	if o.Job != "backup" {
		fmt.Println("  This can take a few minutes. Don't switch the printer off.")
	}
	if err := start(current(), o); err != nil {
		bad(err.Error())
		return false
	}
	at, lost, text := 0, false, ""
	what := func() string {
		if o.Job == "install" {
			return stages[at].what
		}
		return title
	}
	ended := waiting(what())
	for {
		time.Sleep(300 * time.Millisecond)
		jobMu.Lock()
		j := *now
		jobMu.Unlock()
		text = strings.Join(j.Lines, "\n")
		for o.Job == "install" && at < len(stages)-1 && stages[at].done.MatchString(text) {
			ended()
			good(stages[at].what)
			at++
			ended = waiting(what())
		}
		if j.Lost != lost {
			lost = j.Lost
			ended()
			if lost {
				fmt.Println("  No contact with the printer. It goes on by itself, and this keeps trying.")
			}
			ended = waiting(what())
		}
		if !j.Ended {
			continue
		}
		ended()
		if !j.OK {
			bad(reason(text, "Something went wrong."))
			fmt.Println("  Help: https://github.com/chrisgeorgeb/m1d-unleashed/blob/main/SUPPORT.md")
			if answer("Press Enter to close, or type d for the details:") == "d" {
				fmt.Println("\n" + text)
			}
			leaveNow(1)
		}
		break
	}
	switch o.Job {
	case "install":
		good(stages[at].what)
		head("Your M1D is unleashed")
	case "remove":
		head("M1D Unleashed is uninstalled")
		fmt.Println("  The printer has Sovol's own software and screen again.")
	case "backup":
		head("Your settings are backed up")
		fmt.Println("  To keep a copy, open the printer's web page, go to Machine, and download m1d-settings-backup.tar.gz.")
	}
	for _, line := range strings.Split(text, "\n") {
		if note, ok := strings.CutPrefix(line, "NOTE: "); ok && note != "" {
			fmt.Println("  " + strings.ToUpper(note[:1]) + note[1:])
		}
	}
	if o.Job == "install" {
		fmt.Println("  The touchscreen now offers a short test. Do it with an empty bed:")
		fmt.Println("  https://chrisgbrown.com/m1d-unleashed/install#first-tests")
	}
	fmt.Println()
	return false
}

// textStart looks only at one address in a test
func textStart(only, address string) {
	if err := useTerminal(); err != nil {
		os.Exit(3)
	}
	textMode(func() search {
		if only != "" {
			return find([]string{only}, nil)
		}
		return find(homeAddresses())
	}, address)
}
