// Gets the newest release from GitHub and checks it. This program holds no package itself, so an
// old copy of it still installs the newest version.
//
// This file may be distributed under the terms of the GNU GPLv3 license.
package main

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"path"
	"regexp"
	"strings"
	"sync"
	"time"
)

var releases = "https://github.com/chrisgeorgeb/m1d-unleashed/releases"

// What this program can work with. manifest.json has the numbers that a package needs. Raise
// both when m1d.py wants other options, or when the owner must read another text before the install.
// tests/check_package.py compares them
const (
	setupNumber = 1
	reportsText = 3
)

type part struct {
	Name  string `json:"name"`
	Title string `json:"title"`
	On    bool   `json:"on"`
}

type release struct {
	version string
	sum     string
	pack    []byte
	parts   []part // the parts on request
	changes string // CHANGELOG.md
	address string // where reports go. Empty: the owner isn't asked
}

var (
	newestMu sync.Mutex
	newest   *release
)

var (
	sumLine  = regexp.MustCompile(`(?m)^([0-9a-f]{64}) [ *](m1d-unleashed-([0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4})\.tar\.gz)\r?$`)
	partName = regexp.MustCompile(`^[a-z0-9_]{1,40}$`)
)

var (
	errNoContact = errors.New("The newest version could not be downloaded from GitHub. Is this computer on the internet?")
	errNoRelease = errors.New("There is no version to download on GitHub at the moment. Try again later.")
	errDamaged   = errors.New("The download is damaged. Nothing was copied to the printer. Try again.")
	errTooOld    = errors.New("The newest version needs a newer setup program. " + releases)
)

func fetch(from string, most int64) ([]byte, error) {
	c := http.Client{Timeout: 10 * time.Minute, CheckRedirect: func(r *http.Request, via []*http.Request) error {
		if len(via) > 5 || via[0].URL.Scheme == "https" && r.URL.Scheme != "https" {
			return errors.New("a wrong way")
		}
		return nil
	}}
	r, err := c.Get(from)
	if err != nil {
		return nil, errNoContact
	}
	defer r.Body.Close()
	if r.StatusCode == 404 {
		return nil, errNoRelease
	}
	if r.StatusCode != 200 {
		return nil, errNoContact
	}
	b, err := io.ReadAll(io.LimitReader(r.Body, most+1))
	if err != nil {
		return nil, errNoContact
	}
	if int64(len(b)) > most {
		return nil, errDamaged
	}
	return b, nil
}

// getNewest asks GitHub each time, and downloads the package only when there is another one
func getNewest() (*release, error) {
	newestMu.Lock()
	defer newestMu.Unlock()
	sums, err := fetch(releases+"/latest/download/SHA256SUMS", 100000)
	if err != nil {
		return nil, err
	}
	found := sumLine.FindAllStringSubmatch(string(sums), -1)
	if len(found) != 1 {
		return nil, errDamaged
	}
	sum, file, version := found[0][1], found[0][2], found[0][3]
	if newest != nil && newest.sum == sum && newest.version == version {
		return newest, nil
	}
	// By its number, not "latest": a version published at this moment must not mix with this one
	pack, err := fetch(releases+"/download/v"+version+"/"+file, 64<<20)
	if err != nil {
		return nil, err
	}
	if s := sha256.Sum256(pack); hex.EncodeToString(s[:]) != sum {
		return nil, errDamaged
	}
	r := &release{version: version, sum: sum, pack: pack}
	if err := r.read(); err != nil {
		return nil, err
	}
	newest = r
	return r, nil
}

func (r *release) read() error {
	z, err := gzip.NewReader(bytes.NewReader(r.pack))
	if err != nil {
		return errDamaged
	}
	fits := false
	for t := tar.NewReader(z); ; {
		h, err := t.Next()
		if err == io.EOF && fits {
			return nil
		}
		if err != nil {
			return errDamaged
		}
		if strings.Count(path.Clean(h.Name), "/") != 1 {
			continue
		}
		if path.Base(h.Name) == "CHANGELOG.md" {
			b, _ := io.ReadAll(io.LimitReader(t, 1<<20))
			r.changes = string(b)
		}
		if path.Base(h.Name) != "manifest.json" {
			continue
		}
		var m struct {
			Version string
			Setup   int
			Order   []string
			AddOns  map[string]struct{ Kind, Title string } `json:"add_ons"`
			Reports struct {
				Text    int
				Address string
			}
		}
		if json.NewDecoder(t).Decode(&m) != nil || m.Version != r.version {
			return errDamaged
		}
		if m.Setup > setupNumber || m.Reports.Text != reportsText {
			return errTooOld
		}
		r.address = m.Reports.Address
		for _, n := range m.Order {
			if m.AddOns[n].Kind == "trial" && partName.MatchString(n) {
				r.parts = append(r.parts, part{Name: n, Title: m.AddOns[n].Title})
			}
		}
		fits = true
	}
}

var (
	versionLine = regexp.MustCompile(`^## (\d+\.\d+\.\d+)\b`)
	boldStart   = regexp.MustCompile(`^- \*\*(.+?)\*\*`)
)

// since gives the words in bold of all versions after the installed one, as on the touchscreen
func (r *release) since(installed string) []string {
	out, wanted := []string{}, false
	for _, line := range strings.Split(r.changes, "\n") {
		if m := versionLine.FindStringSubmatch(line); m != nil {
			wanted = number(m[1]) > number(installed)
		}
		if m := boldStart.FindStringSubmatch(line); m != nil && wanted && len(out) < 4 {
			out = append(out, m[1])
		}
	}
	return out
}

// chosen is the release that the last check copied to the printer
func chosen() *release {
	newestMu.Lock()
	defer newestMu.Unlock()
	return newest
}
