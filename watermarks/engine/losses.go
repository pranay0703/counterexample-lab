package main

import (
	"fmt"
	"math/big"
)

// Histories with the same cursors and closed windows have identical
// futures for a record-level question, irrespective of sums or past loss.
type progress struct {
	pos    cursor
	closed uint8
}

type exposure struct {
	Method      string              `json:"method,omitempty"`
	Schedules   *big.Int            `json:"schedules"`
	Dropped     map[string]*big.Int `json:"dropped_orders"`
	States      int                 `json:"states"`
	Transitions int                 `json:"transitions"`
}

// losses reports unconditional schedule counts. Candidate fences are
// optional, so none are imposed. Base dependencies remain in force.
func (s *stream) losses() (*exposure, error) {
	const limit = 250000
	suffix := make(map[progress]*big.Int)
	result := &exposure{Dropped: make(map[string]*big.Int)}
	for _, events := range s.actions {
		for _, e := range events {
			if e.bucket >= 0 {
				result.Dropped[e.name] = new(big.Int)
			}
		}
	}
	advance := func(at progress, p int) (progress, bool) {
		child, ok := s.step(state{pos: at.pos, closed: at.closed}, p)
		return progress{child.pos, child.closed}, ok
	}
	// Acyclic by construction: every edge consumes one additional action.
	var completions func(progress, int) (*big.Int, error)
	completions = func(at progress, depth int) (*big.Int, error) {
		if v, ok := suffix[at]; ok {
			return v, nil
		}
		if len(suffix) >= limit {
			return nil, fmt.Errorf("exceeded %d loss states", limit)
		}
		total := new(big.Int)
		suffix[at] = total
		if depth == s.size {
			total.SetInt64(1)
			return total, nil
		}
		for p := 0; p < s.n; p++ {
			next, ok := advance(at, p)
			if !ok {
				continue
			}
			result.Transitions++
			tail, err := completions(next, depth+1)
			if err != nil {
				return nil, err
			}
			total.Add(total, tail)
		}
		return total, nil
	}
	n, err := completions(progress{}, 0)
	if err != nil {
		return nil, err
	}
	if n.Sign() == 0 {
		return nil, fmt.Errorf("base dependencies are cyclic")
	}
	result.Schedules = n
	result.States = len(suffix)

	// Each complete delivery crosses exactly one edge for each record.
	// Charge a late edge the Cartesian product of its prefixes and suffixes.
	layer := map[progress]*big.Int{{}: big.NewInt(1)}
	var through big.Int
	for depth := 0; depth < s.size; depth++ {
		frontier := make(map[progress]*big.Int)
		for at, prefixes := range layer {
			for p := 0; p < s.n; p++ {
				next, ok := advance(at, p)
				if !ok {
					continue
				}
				e := s.actions[p][at.pos[p]]
				if e.bucket >= 0 && e.bucket < int(at.closed) {
					count := result.Dropped[e.name]
					count.Add(count, through.Mul(prefixes, suffix[next]))
				}
				if frontier[next] == nil {
					frontier[next] = new(big.Int)
				}
				frontier[next].Add(frontier[next], prefixes)
			}
		}
		layer = frontier
	}
	return result, nil
}
