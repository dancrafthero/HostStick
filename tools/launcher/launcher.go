// Command launcher is HostStick's native Linux entry point.
//
// File managers run an executable on double-click but open scripts and
// .desktop files in a text editor (GNOME, COSMIC, ...), so the Linux launcher
// ships as a small binary. It runs tools/start-stop-hoststick.sh (which calls
// `hoststick.py toggle`) in a terminal, or headless if none is available.
//
// The HostStick root is derived from this binary's own location, so the drive
// can be mounted anywhere.
package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

func main() {
	exe, err := os.Executable()
	if err != nil {
		os.Exit(1)
	}
	if resolved, err := filepath.EvalSymlinks(exe); err == nil {
		exe = resolved
	}
	script := filepath.Join(filepath.Dir(exe), "..", "tools", "start-stop-hoststick.sh")

	// Prefer a terminal so the user sees the panel address / result; the script
	// also sends a desktop notification, so a headless run still informs.
	terminals := [][]string{
		{"x-terminal-emulator", "-e"},
		{"gnome-terminal", "--"},
		{"konsole", "-e"},
		{"xfce4-terminal", "-x"},
		{"xterm", "-e"},
	}
	for _, t := range terminals {
		path, err := exec.LookPath(t[0])
		if err != nil {
			continue
		}
		argv := append([]string{}, t...)
		argv = append(argv, "bash", script)
		argv[0] = path
		_ = syscall.Exec(path, argv, os.Environ()) // replaces this process
	}

	if path, err := exec.LookPath("bash"); err == nil {
		_ = syscall.Exec(path, []string{"bash", script}, os.Environ())
	}
	os.Exit(1)
}
