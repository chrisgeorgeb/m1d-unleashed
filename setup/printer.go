// Finds the printer, signs in, and lets m1d.py do the work there.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"runtime"
	"slices"
	"sort"
	"strings"
	"sync"
	"syscall"
	"time"

	"golang.org/x/crypto/ssh"
)

// The login that these printers usually have from the start. The page asks for a password after a refusal
const user, standardPassword, folder = "sovol", "sovol", "m1d-unleashed-setup"

var sshPort, moonPort = "22", "7125"

var errRefused = errors.New("The printer refused this password.")

// ---- Find the printer ----

type found struct {
	Address string `json:"address"`
	Name    string `json:"name"`
	M1D     bool   `json:"m1d"`
}

// Two of Sovol's macros for the M1D. Other printers don't have them
var signs = []string{"gcode_macro _change_nozzle_var", "gcode_macro _aux_preheat"}

func ask(address, path string, to any) {
	c := http.Client{Timeout: 4 * time.Second}
	r, err := c.Get("http://" + net.JoinHostPort(address, moonPort) + path)
	if err != nil {
		return
	}
	defer r.Body.Close()
	json.NewDecoder(io.LimitReader(r.Body, 4<<20)).Decode(to)
}

// look asks one address if it is a printer. It sends nothing but two questions to Moonraker
func look(address string, wait time.Duration) *found {
	f, _ := lookAt(address, wait)
	return f
}

func lookAt(address string, wait time.Duration) (*found, error) {
	c, err := net.DialTimeout("tcp", net.JoinHostPort(address, moonPort), wait)
	if err != nil {
		return nil, err
	}
	c.Close()
	var info struct{ Result struct{ Hostname string } }
	var list struct{ Result struct{ Objects []string } }
	ask(address, "/printer/info", &info)
	ask(address, "/printer/objects/list", &list)
	have := strings.ToLower("\n" + strings.Join(list.Result.Objects, "\n") + "\n")
	m1d := true
	for _, s := range signs {
		m1d = m1d && strings.Contains(have, "\n"+s+"\n")
	}
	return &found{address, info.Result.Hostname, m1d}, nil
}

// homeAddresses are the 254 neighbours in each private network of this computer, and the ones that a
// Mac can hide from this program: not this computer itself, and not what is behind a VPN
func homeAddresses() (out []string, hidden map[string]bool) {
	cards, _ := net.Interfaces()
	seen, mine := map[string]bool{}, []string{}
	hidden = map[string]bool{}
	for _, card := range cards {
		all, _ := card.Addrs()
		for _, a := range all {
			n, ok := a.(*net.IPNet)
			if !ok || n.IP.To4() == nil || !n.IP.IsPrivate() {
				continue
			}
			ip := n.IP.To4()
			mine = append(mine, ip.String())
			if base := fmt.Sprintf("%d.%d.%d.", ip[0], ip[1], ip[2]); !seen[base] {
				seen[base] = true
				for i := 1; i < 255; i++ {
					out = append(out, base+fmt.Sprint(i))
					hidden[base+fmt.Sprint(i)] = card.Flags&net.FlagBroadcast != 0
				}
			}
		}
	}
	for _, a := range mine {
		hidden[a] = false
	}
	return
}

type search struct {
	Printers []found `json:"printers"`
	Blocked  bool    `json:"blocked"` // the Mac doesn't let this program into the network (yet)
}

var refuse int

// find looks at all addresses. macOS 15 and newer asks the owner if a program may find devices on
// the local network. Until the answer is yes, every connection fails at once with "no route to
// host". There is no way to ask macOS for the answer, so this looks at how the connections fail:
// in an open network at least the router refuses, or an empty address stays silent
func find(addresses []string, hidden map[string]bool) search {
	if refuse > 0 {
		refuse--
		return search{[]found{}, true}
	}
	out, mu, wg, room, tried, shut := []found{}, sync.Mutex{}, sync.WaitGroup{}, make(chan bool, 64), 0, 0
	for _, a := range addresses {
		wg.Add(1)
		room <- true
		go func() {
			defer func() { <-room; wg.Done() }()
			f, err := lookAt(a, time.Second)
			mu.Lock()
			defer mu.Unlock()
			if f != nil {
				out = append(out, *f)
			}
			if hidden[a] {
				tried++
				if errors.Is(err, syscall.EHOSTUNREACH) {
					shut++
				}
			}
		}()
	}
	wg.Wait()
	sort.Slice(out, func(i, j int) bool {
		if out[i].M1D != out[j].M1D {
			return out[i].M1D
		}
		return out[i].Address < out[j].Address
	})
	return search{out, runtime.GOOS == "darwin" && tried > 0 && shut == tried && len(out) == 0}
}

// ---- The connection ----

type printer struct {
	mu                sync.Mutex
	address, password string
	key               []byte // the printer's own key. It must stay the same one
	client            *ssh.Client
}

func (p *printer) connect() (*ssh.Client, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.client != nil {
		// A connection that died can keep a question waiting for minutes
		alive := make(chan bool, 1)
		go func(c *ssh.Client) {
			_, _, err := c.SendRequest("keepalive@"+"openssh.com", true, nil)
			alive <- err == nil
		}(p.client)
		select {
		case ok := <-alive:
			if ok {
				return p.client, nil
			}
		case <-time.After(8 * time.Second):
		}
		p.client.Close()
		p.client = nil
	}
	if p.address == "" {
		return nil, errors.New("Sign in to the printer first.")
	}
	other := false
	c, err := ssh.Dial("tcp", net.JoinHostPort(p.address, sshPort), &ssh.ClientConfig{
		User: user, Timeout: 10 * time.Second,
		Auth: []ssh.AuthMethod{ssh.Password(p.password), ssh.KeyboardInteractive(
			func(_, _ string, questions []string, _ []bool) ([]string, error) {
				a := make([]string, len(questions))
				for i := range a {
					a[i] = p.password
				}
				return a, nil
			})},
		HostKeyCallback: func(_ string, _ net.Addr, k ssh.PublicKey) error {
			if p.key == nil {
				p.key = k.Marshal()
			}
			if other = !bytes.Equal(p.key, k.Marshal()); other {
				return errors.New("another key")
			}
			return nil
		}})
	switch {
	case other:
		return nil, errors.New("Another device answers at this address now. Close this program and start it again.")
	case err != nil && strings.Contains(err.Error(), "unable to authenticate"):
		return nil, errRefused
	case err != nil:
		return nil, errors.New("The printer doesn't let this computer sign in. Is it on, and in the same network?")
	}
	p.client = c
	return c, nil
}

// run runs one command on the printer. Every command is made in this file, and the page can only
// choose between them
func (p *printer) run(command string, in io.Reader) (string, error) {
	c, err := p.connect()
	if err != nil {
		return "", err
	}
	s, err := c.NewSession()
	if err != nil {
		return "", err
	}
	defer s.Close()
	s.Stdin = in
	out, err := s.CombinedOutput(command)
	return string(out), err
}

// stopped: the command ran and said no. Any other error is a lost connection
func stopped(err error) bool {
	var e *ssh.ExitError
	return errors.As(err, &e)
}

func (p *printer) copyPackage(n *release) error {
	// The lock: an installer from an earlier try may still work in that folder
	out, err := p.run("umask 077 && mkdir -p ~/"+folder+" && cd ~/"+folder+" && flock -n lock true && "+
		"rm -rf package package.tar.gz ended log && mkdir package && cat > package.tar.gz && sha256sum package.tar.gz && "+
		"tar xzf package.tar.gz -C package --strip-components=1", bytes.NewReader(n.pack))
	if err == nil && strings.HasPrefix(out, n.sum+" ") {
		return nil
	}
	if err != nil && !stopped(err) {
		return lost(err)
	}
	return errors.New("The package could not be copied to the printer. The installer may still be running from an earlier try, or the disk is full. Wait two minutes, then try again.")
}

func lost(err error) error {
	if strings.HasSuffix(err.Error(), ".") { // one of the texts above
		return err
	}
	return errors.New("The connection to the printer stopped. Try again.")
}

func (p *printer) leave() {
	p.mu.Lock()
	signedIn := p.client != nil
	p.mu.Unlock()
	if !signedIn {
		return
	}
	done := make(chan bool)
	go func() {
		p.run("cd ~/"+folder+" && flock -n lock rm -rf ~/"+folder, nil)
		close(done)
	}()
	select {
	case <-done:
	case <-time.After(5 * time.Second):
	}
}

// ---- What is on the printer ----

type checked struct {
	OK        bool     `json:"ok"`
	Installed string   `json:"installed"`
	Newer     bool     `json:"newer"` // the printer has a newer version than the newest release
	Package   string   `json:"package"`
	Parts     []part   `json:"parts"`
	Address   string   `json:"address"` // where reports go. Empty: don't ask
	Reports   string   `json:"reports"` // what the owner chose before: on, off, or nothing yet
	News      []string `json:"news"`    // what is better in the versions since the installed one
	Text      string   `json:"text"`
}

func number(v string) (n int) {
	var a, b, c int
	fmt.Sscanf(v, "%d.%d.%d", &a, &b, &c)
	return a*1e8 + b*1e4 + c
}

func check(p *printer) (*checked, error) {
	n, err := getNewest()
	if err != nil {
		return nil, err
	}
	if err := p.copyPackage(n); err != nil {
		return nil, err
	}
	r := &checked{Package: n.version, Parts: []part{}}
	in := "cd ~/" + folder + "/package && "
	out, err := p.run(in+"python3 -B m1d.py check", nil)
	if err != nil && !stopped(err) {
		return nil, lost(err)
	}
	r.OK, r.Text = err == nil, strings.TrimSpace(out)
	// The new touchscreen belongs to the install, so it must fit too
	out, err = p.run(in+"python3 -B touchscreen/install.py check && { sudo -n true || { echo 'STOPPED: the user sovol needs a password for sudo on this printer'; false; }; }", nil)
	if err != nil && !stopped(err) {
		return nil, lost(err)
	}
	if err != nil && r.OK {
		r.OK, r.Text = false, strings.TrimSpace(out)
	}
	// What m1d.py wrote down itself.
	out, err = p.run(`cat ~/m1d-unleashed-state/state.json 2>/dev/null || true`, nil)
	if err != nil && !stopped(err) {
		return nil, lost(err)
	}
	var state struct {
		Version string
		AddOns  []string `json:"add_ons"`
	}
	json.Unmarshal([]byte(out), &state)
	r.Installed = state.Version
	out, err = p.run("cat ~/m1d-unleashed-state/reports/choice.json 2>/dev/null || true", nil)
	if err != nil && !stopped(err) {
		return nil, lost(err)
	}
	var choice struct {
		Text int
		On   bool
	}
	r.Address = n.address
	if json.Unmarshal([]byte(out), &choice) == nil && choice.Text == reportsText {
		r.Reports = map[bool]string{true: "on", false: "off"}[choice.On]
	}
	if state.Version != "" {
		r.News = n.since(state.Version)
	}
	r.Newer = number(state.Version) > number(n.version)
	for _, x := range n.parts {
		x.On = slices.Contains(state.AddOns, x.Name)
		r.Parts = append(r.Parts, x)
	}
	return r, nil
}

// ---- The work ----

type order struct {
	Job     string   `json:"job"`
	With    []string `json:"with"`
	Without []string `json:"without"`
	Reports string   `json:"reports"` // on, off, or nothing if the owner wasn't asked
}

func (o order) command() (string, error) {
	switch o.Job {
	case "remove":
		return "python3 -B -u m1d.py uninstall --restart", nil
	case "backup":
		return "python3 -B -u m1d.py save", nil
	case "install":
		c := "python3 -B -u m1d.py install --restart"
		switch o.Reports {
		case "on", "off":
			c += " --reports " + o.Reports
		case "":
		default:
			return "", errors.New("There is no such answer.")
		}
		n := chosen()
		if n == nil {
			return "", errors.New("Check the printer first.")
		}
		for i, names := range [][]string{o.With, o.Without} {
			for _, name := range names {
				if !slices.ContainsFunc(n.parts, func(p part) bool { return p.Name == name }) {
					return "", errors.New("There is no such part.")
				}
				c += []string{" --with ", " --without "}[i] + name
			}
		}
		return c, nil
	}
	return "", errors.New("There is no such job.")
}

type job struct {
	Name  string   `json:"name"`
	Lines []string `json:"lines"`
	Ended bool     `json:"ended"`
	OK    bool     `json:"ok"`
	Lost  bool     `json:"lost"`
}

var (
	jobMu sync.Mutex
	now   *job
)

func busy() bool {
	jobMu.Lock()
	defer jobMu.Unlock()
	return now != nil && !now.Ended
}

// start lets the printer do the work by itself. It then also ends well if this computer goes to
// sleep or the Wi-Fi stops. This program only reads along
func start(p *printer, o order) error {
	command, err := o.command()
	if err != nil {
		return err
	}
	jobMu.Lock()
	if now != nil && !now.Ended {
		jobMu.Unlock()
		return errors.New("The printer is still busy with the last job.")
	}
	j := &job{Name: o.Job, Lines: []string{}}
	now = j
	jobMu.Unlock()
	end := func(ok bool, line string) {
		jobMu.Lock()
		j.Ended, j.OK, j.Lost = true, ok, false
		if line != "" {
			j.Lines = append(j.Lines, line)
		}
		jobMu.Unlock()
	}
	script := "cd ~/" + folder + "/package || exit 1\n{ " + command + "; }\necho $? > ../ended.new\nmv ../ended.new ../ended\n"
	if _, err := p.run("cd ~/"+folder+" && flock -n lock true && rm -f ended log && cat > job.sh && : > log && "+
		"(setsid flock -n lock sh job.sh </dev/null >log 2>&1 &)", strings.NewReader(script)); err != nil {
		end(false, "STOPPED: the job did not start on the printer. Check the printer, then try again.")
		return nil
	}
	go func() {
		heard := time.Now()
		for {
			time.Sleep(700 * time.Millisecond)
			// "ended" is read before the log. If it is there, the log is complete
			out, err := p.run("cd ~/"+folder+" && { cat ended 2>/dev/null || echo; } && cat log", nil)
			jobMu.Lock()
			j.Lost = err != nil
			jobMu.Unlock()
			if err != nil {
				if time.Since(heard) > 10*time.Minute {
					end(false, "STOPPED: the printer has not answered for 10 minutes. Look at the printer. When it is back, sign in again to see what is installed.")
					return
				}
				time.Sleep(2 * time.Second)
				continue
			}
			heard = time.Now()
			code, log, _ := strings.Cut(out, "\n")
			jobMu.Lock()
			j.Lines = strings.Split(strings.TrimRight(log, "\n"), "\n")
			jobMu.Unlock()
			if code != "" {
				end(code == "0", "")
				return
			}
		}
	}()
	return nil
}
