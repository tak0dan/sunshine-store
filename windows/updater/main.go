// SPDX-License-Identifier: GPL-3.0-or-later

// SunshineStoreSetup installs and updates Sunshine Store on Windows.
//
// It asks git's listing for the newest release tag, downloads that tag's install.ps1 over HTTPS and
// runs it. That script is the installer: it installs Python when it is missing, prepares the new
// version beside the old one and switches only when everything works, all without administrator
// rights. This program only adds what a script cannot offer: something to double-click, "is there
// anything to do", and winget when Windows has not registered it yet.
package main

import (
	"bufio"
	"bytes"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

const repository = "tak0dan/sunshine-store"

// Variables so that tests can point them at a local server.
var (
	listingURL = "https://github.com/" + repository + ".git/info/refs?service=git-upload-pack"
	scriptURL  = "https://raw.githubusercontent.com/" + repository + "/%s/install.ps1"
	client     = &http.Client{Timeout: 60 * time.Second, CheckRedirect: httpsOnly}
)

func httpsOnly(r *http.Request, via []*http.Request) error {
	if r.URL.Scheme != "https" {
		return fmt.Errorf("refusing to be redirected to %s", r.URL)
	}
	if len(via) >= 10 {
		return errors.New("too many redirects")
	}
	return nil
}

func download(url string) ([]byte, error) {
	var last error
	for attempt := 1; attempt <= 3; attempt++ {
		body, status, err := get(url)
		if err == nil {
			return body, nil
		}
		last = err
		if status == 403 || status == 404 { // waiting does not help
			break
		}
		if attempt < 3 {
			time.Sleep(retryDelay * time.Duration(attempt))
		}
	}
	return nil, last
}

var retryDelay = 3 * time.Second

func get(url string) ([]byte, int, error) {
	request, err := http.NewRequest("GET", url, nil)
	if err != nil {
		return nil, 0, err
	}
	request.Header.Set("User-Agent", "sunshine-store-setup")
	reply, err := client.Do(request)
	if err != nil {
		return nil, 0, err
	}
	defer reply.Body.Close()
	if reply.StatusCode != 200 {
		return nil, reply.StatusCode, fmt.Errorf("%s: %s", url, reply.Status)
	}
	const limit = 4 << 20
	body, err := io.ReadAll(io.LimitReader(reply.Body, limit+1))
	if err == nil && len(body) > limit {
		err = fmt.Errorf("%s: unexpectedly large", url)
	}
	return body, reply.StatusCode, err
}

var (
	tagInListing = regexp.MustCompile(`refs/tags/([^\s\x00^]+)`)
	plainVersion = regexp.MustCompile(`^v?\d{1,6}(\.\d{1,6}){1,3}$`)
	appVersion   = regexp.MustCompile(`(?m)^VERSION\s*=\s*["'](\d+(\.\d+)+)["']`)
)

// compare orders two plain versions; "v" is ignored and 1.2 equals 1.2.0.
func compare(a, b string) int {
	x, y := strings.Split(strings.TrimPrefix(a, "v"), "."), strings.Split(strings.TrimPrefix(b, "v"), ".")
	for i := 0; i < len(x) || i < len(y); i++ {
		var m, n int
		if i < len(x) {
			m, _ = strconv.Atoi(x[i])
		}
		if i < len(y) {
			n, _ = strconv.Atoi(y[i])
		}
		if m != n {
			if m < n {
				return -1
			}
			return 1
		}
	}
	return 0
}

// newest is the newest whole plain version tag in git's listing: no pre-releases.
func newest(listing []byte) (string, error) {
	best := ""
	for _, found := range tagInListing.FindAllSubmatch(listing, -1) {
		tag := string(found[1])
		if plainVersion.MatchString(tag) && (best == "" || compare(tag, best) > 0) {
			best = tag
		}
	}
	if best == "" {
		return "", errors.New("the list of releases holds no release")
	}
	return best, nil
}

// installed is the version of the store that is there, or "".
func installed(localAppData string) string {
	if localAppData == "" {
		return ""
	}
	text, err := os.ReadFile(filepath.Join(localAppData, "sunshine-store", "app", "app.py"))
	if err != nil {
		return ""
	}
	if found := appVersion.FindSubmatch(text); found != nil {
		return string(found[1])
	}
	return ""
}

// needed says whether to run the installer, and what to tell the user. It never goes back.
func needed(have, tag string, repair bool) (bool, string) {
	release := strings.TrimPrefix(tag, "v")
	switch {
	case have == "":
		return true, "Installing Sunshine Store " + release
	case compare(have, tag) < 0:
		return true, "Updating Sunshine Store " + have + " to " + release
	case compare(have, tag) > 0:
		return false, "Sunshine Store " + have + " is installed, newer than the newest release (" + release + "). Nothing to do."
	case repair:
		return true, "Reinstalling Sunshine Store " + release
	}
	return false, "Sunshine Store " + have + " is up to date."
}

func installScript(tag string) ([]byte, error) {
	script, err := download(fmt.Sprintf(scriptURL, tag))
	if err != nil {
		return nil, err
	}
	// A captive portal or a cut-off answer must not be run.
	text := bytes.TrimSpace(script)
	if !bytes.HasPrefix(text, []byte("# Sunshine Store")) || !bytes.HasSuffix(text, []byte("}")) {
		return nil, errors.New("the downloaded file is not the Sunshine Store installer, or it is incomplete")
	}
	return script, nil
}

// powershell is addressed by its full path, so nothing in the current folder can pose as it.
func powershell() string {
	root := os.Getenv("SystemRoot")
	if root == "" {
		root = `C:\Windows`
	}
	return filepath.Join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
}

func runPowerShell(command string, extraEnv ...string) error {
	cmd := exec.Command(powershell(), "-NoProfile", "-Command", command)
	cmd.Env = append(os.Environ(), extraEnv...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	return cmd.Run()
}

// ensureWinget registers the App Installer that Windows ships; a fresh account may not have it yet.
// Without winget the store still installs, so a failure is only reported.
func ensureWinget() {
	if _, err := exec.LookPath("winget"); err == nil {
		return
	}
	fmt.Println("==> winget is not available yet; registering Windows' App Installer")
	err := runPowerShell("$ErrorActionPreference='Stop'; Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe")
	if err == nil {
		if local := os.Getenv("LOCALAPPDATA"); local != "" {
			if _, err = os.Lstat(filepath.Join(local, "Microsoft", "WindowsApps", "winget.exe")); err == nil {
				return
			}
		}
	}
	fmt.Println("    winget could not be set up. Install \"App Installer\" from the Microsoft Store:")
	fmt.Println("    https://apps.microsoft.com/detail/9NBLGGH4NNS1")
}

func install(tag string) error {
	script, err := installScript(tag)
	if err != nil {
		return err
	}
	folder, err := os.MkdirTemp("", "sunshine-store-setup-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(folder)
	path := filepath.Join(folder, "install.ps1")
	if err := os.WriteFile(path, script, 0o600); err != nil {
		return err
	}
	ensureWinget()
	// Run as the README's one-liner does (its text, not a script file), so no execution policy is changed.
	return runPowerShell("$ErrorActionPreference='Stop'; Invoke-Expression (Get-Content -Raw -LiteralPath $env:SUNSTORE_SETUP_SCRIPT)",
		"SUNSTORE_REF="+tag, "SUNSTORE_SETUP_SCRIPT="+path)
}

// agreed asks before anything is changed; no answer (closed input) means no.
func agreed(in *bufio.Reader, out io.Writer) bool {
	fmt.Fprint(out, "Continue? [Y/n] ")
	answer, err := in.ReadString('\n')
	answer = strings.ToLower(strings.TrimSpace(answer))
	return err == nil && (answer == "" || answer == "y" || answer == "yes")
}

var installer = install // replaced in tests

// Exit codes: 0 done, up to date or declined, 1 failed, 10 (--check only) an installation or update is waiting.
func run(check, repair, yes bool, in *bufio.Reader, out io.Writer) int {
	listing, err := download(listingURL)
	var tag string
	if err == nil {
		tag, err = newest(listing)
	}
	if err != nil {
		fmt.Fprintln(out, "error: the newest release could not be found out:", err)
		fmt.Fprintln(out, "Nothing was changed. Check the connection to GitHub and try again.")
		return 1
	}
	todo, message := needed(installed(os.Getenv("LOCALAPPDATA")), tag, repair)
	fmt.Fprintln(out, message)
	if !todo {
		return 0
	}
	if check {
		return 10
	}
	if !yes {
		fmt.Fprintln(out, "This runs the installer of that release for your user. It installs what is missing (UNI, and Python if there is none).")
		if !agreed(in, out) {
			fmt.Fprintln(out, "Nothing was changed.")
			return 0
		}
	}
	if err := installer(tag); err != nil {
		fmt.Fprintln(out, "error:", err) // the installer has already said what state it left behind
		return 1
	}
	return 0
}

func main() {
	check := flag.Bool("check", false, "only say whether there is something to install (exit code 10)")
	repair := flag.Bool("repair", false, "install the newest release again even when it is already there")
	yes := flag.Bool("yes", false, "install without asking first")
	quiet := flag.Bool("quiet", false, "do not wait for Enter at the end")
	flag.Parse()
	in := bufio.NewReader(os.Stdin)
	code := run(*check, *repair, *yes, in, os.Stdout)
	if !*quiet && !*check { // double-clicked: the window must not vanish with the message
		fmt.Print("\nPress Enter to close.")
		in.ReadString('\n')
	}
	os.Exit(code)
}
