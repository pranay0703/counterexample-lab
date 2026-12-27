package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
)

func run(args []string) error {
	losses := len(args) == 2 && args[0] == "--losses"
	if losses {
		args = args[1:]
	}
	if len(args) != 1 {
		return fmt.Errorf("usage: window-count [--losses] FILE.json")
	}
	f, err := os.Open(args[0])
	if err != nil {
		return err
	}
	defer f.Close()
	input, err := io.ReadAll(io.LimitReader(f, (128<<10)+1))
	if err != nil {
		return err
	}
	s, err := compile(input)
	if err != nil {
		return err
	}
	var r any
	if losses {
		r, err = s.losses()
	} else {
		r, err = s.solve()
	}
	if err != nil {
		return err
	}
	return json.NewEncoder(os.Stdout).Encode(r)
}

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "window-count:", err)
		os.Exit(1)
	}
}
