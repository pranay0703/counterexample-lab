package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
)

func readStream(path string) (*stream, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	input, err := io.ReadAll(io.LimitReader(f, (128<<10)+1))
	if err != nil {
		return nil, err
	}
	return compile(input)
}

func run(args []string) error {
	out := json.NewEncoder(os.Stdout)
	if len(args) == 1 && args[0] != "--losses" && args[0] != "--marginals" {
		s, err := readStream(args[0])
		if err != nil {
			return err
		}
		result, err := s.solve()
		if err != nil {
			return err
		}
		return out.Encode(result)
	}
	if len(args) < 2 || len(args) > 257 || (args[0] != "--losses" && args[0] != "--marginals") {
		return fmt.Errorf("usage: window-count FILE.json | window-count (--losses|--marginals) FILE.json [FILE.json ...] (up to 256 files)")
	}
	reports, err := batch(args[0], args[1:])
	if err != nil {
		return err
	}
	if len(reports) == 1 {
		return out.Encode(reports[0])
	}
	return out.Encode(reports)
}

// Emit only after every file succeeds. Keep only the small reports across inputs.
func batch(mode string, paths []string) ([]*exposure, error) {
	reports := make([]*exposure, 0, len(paths))
	for _, path := range paths {
		s, err := readStream(path)
		if err != nil {
			return nil, fmt.Errorf("%s: %w", path, err)
		}
		var r *exposure
		if mode == "--marginals" {
			r, err = s.marginals()
		} else {
			r, err = s.losses()
		}
		if err != nil {
			return nil, fmt.Errorf("%s: %w", path, err)
		}
		reports = append(reports, r)
	}
	return reports, nil
}

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "window-count:", err)
		os.Exit(1)
	}
}
