package main

import (
	"bufio"
	"bytes"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const listing = "001e# service=git-upload-pack\n0000015faaaa HEAD\x00multi_ack\n003dbbbb refs/tags/v0.5.0\n" +
	"0040bbbb refs/tags/v0.5.0^{}\n003dcccc refs/tags/v0.10.1\n003ddddd refs/tags/v0.9.9\n0041eeee refs/tags/v0.11.0-rc1\n" +
	"0040ffff refs/tags/v0.12.0rc1\n003bffff refs/tags/0.10.2\n003bffff refs/tags/v7\n003bffff refs/tags/nightly\n0000"

func TestNewestTag(t *testing.T) {
	if tag, err := newest([]byte(listing)); err != nil || tag != "0.10.2" {
		t.Fatal(tag, err)
	}
	for _, bad := range []string{"", "<html>rate limited</html>", "aaaa refs/tags/v1.0-rc1\n", "aaaa refs/tags/v1;calc\n"} {
		if tag, err := newest([]byte(bad)); err == nil {
			t.Fatalf("%q gave %q", bad, tag)
		}
	}
}

func TestCompare(t *testing.T) {
	for _, c := range []struct {
		a, b string
		want int
	}{{"v0.9.2", "0.9.2", 0}, {"0.9", "0.9.0", 0}, {"0.9.9", "0.10.0", -1}, {"1.0", "0.99.99", 1}, {"0.9.2.1", "0.9.2", 1}} {
		if got := compare(c.a, c.b); got != c.want {
			t.Errorf("compare(%s, %s) = %d", c.a, c.b, got)
		}
	}
}

func TestNeverGoesBack(t *testing.T) {
	for _, c := range []struct {
		have, tag string
		repair    bool
		want      bool
	}{{"", "v0.9.2", false, true}, {"0.9.1", "v0.9.2", false, true}, {"0.9.2", "v0.9.2", false, false},
		{"0.9.2", "v0.9.2", true, true}, {"0.10.0", "v0.9.2", false, false}, {"0.10.0", "v0.9.2", true, false}} {
		if got, message := needed(c.have, c.tag, c.repair); got != c.want {
			t.Errorf("needed(%q, %q, %v) = %v (%s)", c.have, c.tag, c.repair, got, message)
		}
	}
}

func TestInstalledVersion(t *testing.T) {
	root := t.TempDir()
	if installed(root) != "" || installed("") != "" {
		t.Fatal("nothing is installed")
	}
	app := filepath.Join(root, "sunshine-store", "app")
	os.MkdirAll(app, 0o755)
	os.WriteFile(filepath.Join(app, "app.py"), []byte("import x\r\nVERSION = \"0.9.1\"\r\n"), 0o644)
	if got := installed(root); got != "0.9.1" {
		t.Fatal(got)
	}
}

func serve(t *testing.T, handler http.HandlerFunc) {
	server := httptest.NewTLSServer(handler)
	old, oldList, oldScript, oldDelay := client, listingURL, scriptURL, retryDelay
	trusted := server.Client() // trusts the test certificate; verification stays on
	trusted.CheckRedirect = httpsOnly
	client, listingURL, scriptURL, retryDelay = trusted, server.URL+"/refs", server.URL+"/%s/install.ps1", 0
	t.Cleanup(func() { server.Close(); client, listingURL, scriptURL, retryDelay = old, oldList, oldScript, oldDelay })
}

func TestFailuresChangeNothing(t *testing.T) {
	t.Setenv("LOCALAPPDATA", t.TempDir())
	calls := 0
	serve(t, func(w http.ResponseWriter, r *http.Request) { calls++; w.WriteHeader(500) })
	var out bytes.Buffer
	if code := run(false, false, true, nil, &out); code != 1 || calls != 3 || !strings.Contains(out.String(), "Nothing was changed") {
		t.Fatal(code, calls, out.String())
	}
}

func TestCheckOnly(t *testing.T) {
	t.Setenv("LOCALAPPDATA", t.TempDir())
	serve(t, func(w http.ResponseWriter, r *http.Request) { w.Write([]byte(listing)) })
	var out bytes.Buffer
	if code := run(true, false, false, nil, &out); code != 10 || !strings.Contains(out.String(), "Installing Sunshine Store 0.10.2") {
		t.Fatal(code, out.String())
	}
}

func TestInstallsOnlyWithConsent(t *testing.T) {
	t.Setenv("LOCALAPPDATA", t.TempDir())
	serve(t, func(w http.ResponseWriter, r *http.Request) { w.Write([]byte(listing)) })
	ran := 0
	old := installer
	installer = func(string) error { ran++; return nil }
	defer func() { installer = old }()
	for _, c := range []struct {
		input string
		yes   bool
		want  int
	}{{"", false, 0}, {"n\n", false, 0}, {"what\n", false, 0}, {"y", false, 0}, {"\n", false, 1}, {"Y\r\n", false, 1}, {"", true, 1}} {
		ran = 0
		var out bytes.Buffer
		if code := run(false, false, c.yes, bufio.NewReader(strings.NewReader(c.input)), &out); code != 0 || ran != c.want {
			t.Errorf("input %q yes=%v: code %d, ran %d: %s", c.input, c.yes, code, ran, out.String())
		}
	}
}

func TestOnlyACompleteInstallerIsAccepted(t *testing.T) {
	body := ""
	serve(t, func(w http.ResponseWriter, r *http.Request) { w.Write([]byte(body)) })
	for _, bad := range []string{"", "<html>sign in to the hotel network</html>", "# Sunshine Store for Windows\n& {\n    $x"} {
		body = bad
		if _, err := installScript("v1.0.0"); err == nil {
			t.Errorf("accepted %q", bad)
		}
	}
	real, err := os.ReadFile("../../install.ps1")
	if err != nil {
		t.Skip("not run from the store's repository")
	}
	body = string(real)
	if _, err := installScript("v1.0.0"); err != nil {
		t.Fatal(err)
	}
}

func TestNoPlainHTTPAfterARedirect(t *testing.T) {
	plain := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte(listing)) }))
	defer plain.Close()
	serve(t, func(w http.ResponseWriter, r *http.Request) { http.Redirect(w, r, plain.URL, 302) })
	if _, err := download(listingURL); err == nil || !strings.Contains(err.Error(), "refusing") {
		t.Fatal(err)
	}
}

func TestUntrustedCertificateIsRefused(t *testing.T) {
	server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	defer server.Close()
	old := retryDelay
	retryDelay = 0
	defer func() { retryDelay = old }()
	if _, err := download(server.URL); err == nil {
		t.Fatal("accepted a self-signed certificate")
	}
}
