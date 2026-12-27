package main

import (
	"math/big"
	"slices"
)

// Each bin initially represents exactly one set of satisfied fences.
// The superset transform changes its meaning to "at least this set".
type bin struct {
	count     big.Int
	good, bad *path
}

func (b *bin) absorb(other *bin) {
	b.count.Add(&b.count, &other.count)
	if b.good == nil {
		b.good = other.good
	}
	if b.bad == nil {
		b.bad = other.bad
	}
}

type audit struct {
	Cyclic   int `json:"cyclic"`
	Lossless int `json:"lossless"`
	Lossy    int `json:"lossy"`
}
type conflict struct {
	Satisfied []int   `json:"satisfied"`
	Loss      witness `json:"loss"`
}
type impossible struct {
	Status    string     `json:"status"`
	Plans     audit      `json:"plans"`
	Conflicts []conflict `json:"maximal_conflicts"`
}
type drop struct {
	Without int     `json:"without"`
	Loss    witness `json:"loss"`
}
type solution struct {
	Status    string   `json:"status"`
	Plans     audit    `json:"plans"`
	Selected  []int    `json:"selected"`
	Cost      int64    `json:"cost"`
	Schedules *big.Int `json:"schedules"`
	Example   witness  `json:"example"`
	Tests     []drop   `json:"drop_tests"`
}

func (s *stream) score(mask int) (int64, []int) {
	cost := int64(0)
	chosen := []int{}
	for i, c := range s.costs {
		if mask&(1<<i) != 0 {
			cost += c
			chosen = append(chosen, i)
		}
	}
	return cost, chosen
}

// plan returns either a lossless minimum-cost policy or a family of
// lossy schedules witnessing why no viable subset works.
func (s *stream) plan(leaves []node) any {
	bins := make([]bin, 1<<len(s.costs))
	for i := range leaves {
		v := &leaves[i]
		b := &bins[v.key.mask]
		b.count.Add(&b.count, v.count)
		if v.key.lost {
			b.bad = &v.example
		} else {
			b.good = &v.example
		}
	}
	for i := range s.costs {
		bit := 1 << i
		for m := range bins {
			if m&bit == 0 {
				bins[m].absorb(&bins[m|bit])
			}
		}
	}

	var a audit
	best := -1
	var cost int64
	var chosen []int
	for m := range bins {
		b := &bins[m]
		switch {
		case b.count.Sign() == 0:
			a.Cyclic++
		case b.bad != nil:
			a.Lossy++
		default:
			a.Lossless++
			c, ids := s.score(m)
			shorter := len(ids) < len(chosen) || (len(ids) == len(chosen) && slices.Compare(ids, chosen) < 0)
			if best < 0 || c < cost || (c == cost && shorter) {
				best, cost, chosen = m, c, ids
			}
		}
	}
	if best >= 0 {
		b := &bins[best]
		tests := make([]drop, 0, len(chosen))
		for _, i := range chosen {
			// Dropping a positive-cost fence preserves viability and must allow
			// some loss, since the selected set was cheapest.
			tests = append(tests, drop{i, s.replay(*bins[best^(1<<i)].bad)})
		}
		return solution{"lossless", a, chosen, cost, &b.count, s.replay(*b.good), tests}
	}

	// Every viable fence set is contained in a maximal viable one. A lossy
	// witness there also refutes every subset, with no new graph search.
	var conflicts []conflict
	for m := range bins {
		if bins[m].count.Sign() == 0 {
			continue
		}
		maximal := true
		for i := range s.costs {
			if m&(1<<i) == 0 && bins[m|(1<<i)].count.Sign() != 0 {
				maximal = false
				break
			}
		}
		if maximal {
			_, ids := s.score(m)
			conflicts = append(conflicts, conflict{ids, s.replay(*bins[m].bad)})
		}
	}
	return impossible{"impossible", a, conflicts}
}
