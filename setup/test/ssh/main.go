// A pretend printer's SSH server: the password is in the file PASSWORD, refusals go to PASSWORD.no. Runs commands here with the given environment
package main

import (
	"crypto/ed25519"
	"crypto/rand"
	"errors"
	"fmt"
	"net"
	"os"
	"os/exec"
	"os/signal"
	"sync"
	"syscall"
	"time"

	"golang.org/x/crypto/ssh"
)

func main() {
	c := &ssh.ServerConfig{PasswordCallback: func(m ssh.ConnMetadata, p []byte) (*ssh.Permissions, error) {
		f := os.Getenv("PASSWORD")
		if want, _ := os.ReadFile(f); m.User() == "sovol" && string(p) == string(want) {
			return nil, nil
		}
		if n, err := os.OpenFile(f+".no", os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600); err == nil {
			fmt.Fprintln(n, "no")
			n.Close()
		}
		return nil, errors.New("no")
	}}
	_, k, _ := ed25519.GenerateKey(rand.Reader)
	s, _ := ssh.NewSignerFromKey(k)
	c.AddHostKey(s)
	at := "127.0.0.1:0"
	if len(os.Args) > 1 {
		at = os.Args[1]
	}
	l, err := net.Listen("tcp", at)
	if err != nil {
		panic(err)
	}
	fmt.Println(l.Addr().(*net.TCPAddr).Port)
	// SIGUSR1: the network is gone for four seconds
	var mu sync.Mutex
	var open []net.Conn
	var gone time.Time
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, syscall.SIGUSR1)
	go func() {
		for range sig {
			mu.Lock()
			gone = time.Now().Add(4 * time.Second)
			for _, n := range open {
				n.Close()
			}
			open = nil
			mu.Unlock()
		}
	}()
	for {
		n, err := l.Accept()
		if err != nil {
			return
		}
		mu.Lock()
		if time.Now().Before(gone) {
			n.Close()
			mu.Unlock()
			continue
		}
		open = append(open, n)
		mu.Unlock()
		go func() {
			_, chans, reqs, err := ssh.NewServerConn(n, c)
			if err != nil {
				return
			}
			go func() {
				for r := range reqs {
					r.Reply(true, nil)
				}
			}()
			for nc := range chans {
				ch, rs, _ := nc.Accept()
				go func() {
					for r := range rs {
						r.Reply(r.Type == "exec", nil)
						if r.Type != "exec" {
							continue
						}
						var q struct{ Command string }
						ssh.Unmarshal(r.Payload, &q)
						go func() {
							x := exec.Command("/bin/sh", "-c", q.Command)
							x.Stdin, x.Stdout, x.Stderr = ch, ch, ch
							x.Run()
							ch.SendRequest("exit-status", false, ssh.Marshal(struct{ N uint32 }{uint32(x.ProcessState.ExitCode())}))
							ch.Close()
						}()
					}
				}()
			}
		}()
	}
}
