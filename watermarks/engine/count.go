package main

import (
	"fmt"
	"math/big"
	"slices"
)

// Two bits per producer choice suffice to recover an entire witness.
// Keeping this on each live state avoids retaining prior layers.
type path [maxActions / 4]byte

func (p path) append(t, producer int) path {
	p[t/4] |= byte(producer) << (2 * (t % 4))
	return p
}

type node struct {
	key     state
	count   *big.Int
	example path
}

type metrics struct {
	States      int `json:"states"`
	Transitions int `json:"transitions"`
	Peak        int `json:"peak_layer"`
}

const (
	maxLayer       = 60_000
	maxTransitions = 3_000_000
	maxOutputs     = 4096
)

func (s *stream) count() ([]node, metrics, error) {
	stats := metrics{States: 1, Peak: 1}
	layer := []node{{count: big.NewInt(1)}}
	for depth := 0; depth < s.size; depth++ {
		// Iterate dense slices, never maps, to keep witness selection deterministic.
		index := make(map[state]int, len(layer))
		next := make([]node, 0, len(layer))
		for _, v := range layer {
			for p := 0; p < s.n; p++ {
				key, ok := s.step(v.key, p)
				if !ok {
					continue
				}
				stats.Transitions++
				if stats.Transitions > maxTransitions {
					return nil, stats, fmt.Errorf("exceeded %d transitions", maxTransitions)
				}
				if j, exists := index[key]; exists {
					next[j].count.Add(next[j].count, v.count)
				} else {
					if len(next) == maxLayer {
						return nil, stats, fmt.Errorf("exceeded %d distinct states per layer", maxLayer)
					}
					index[key] = len(next)
					next = append(next, node{key, new(big.Int).Set(v.count), v.example.append(depth, p)})
				}
			}
		}
		if len(next) == 0 {
			return nil, stats, fmt.Errorf("base dependencies are cyclic")
		}
		stats.Peak = max(stats.Peak, len(next))
		stats.States += len(next)
		layer = next
	}
	return layer, stats, nil
}

type witness struct {
	Order   []string `json:"order"`
	Totals  []int64  `json:"totals"`
	Dropped []string `json:"dropped"`
}

func (s *stream) replay(p path) witness {
	w := witness{Order: make([]string, 0, s.size), Dropped: []string{}}
	var st state
	for t := 0; t < s.size; t++ {
		i := int(p[t/4]>>(2*(t%4))) & 3
		e := s.actions[i][st.pos[i]]
		w.Order = append(w.Order, e.name)
		if e.bucket >= 0 && e.bucket < int(st.closed) {
			w.Dropped = append(w.Dropped, e.name)
		}
		st, _ = s.step(st, i)
	}
	w.Totals = st.sums[:len(s.ends)]
	return w
}

type outcome struct {
	Count   *big.Int `json:"count"`
	Witness witness  `json:"witness"`
}
type bounds struct {
	End int     `json:"end"`
	Min witness `json:"min"`
	Max witness `json:"max"`
}
type report struct {
	Plan      any       `json:"plan"`
	Schedules *big.Int  `json:"schedules"`
	Lossless  *big.Int  `json:"lossless"`
	Outputs   []outcome `json:"outputs"`
	Bounds    []bounds  `json:"bounds"`
	Stats     metrics   `json:"stats"`
}

func (s *stream) solve() (*report, error) {
	leaves, stats, err := s.count()
	if err != nil {
		return nil, err
	}
	r := &report{Schedules: new(big.Int), Lossless: new(big.Int), Stats: stats}
	index := make(map[totals]int)
	for _, v := range leaves {
		r.Schedules.Add(r.Schedules, v.count)
		if !v.key.lost {
			r.Lossless.Add(r.Lossless, v.count)
		}
		j, exists := index[v.key.sums]
		if !exists {
			if len(index) == maxOutputs {
				return nil, fmt.Errorf("exceeded %d joint outcomes", maxOutputs)
			}
			j = len(r.Outputs)
			index[v.key.sums] = j
			r.Outputs = append(r.Outputs, outcome{new(big.Int), s.replay(v.example)})
		}
		r.Outputs[j].Count.Add(r.Outputs[j].Count, v.count)
	}
	slices.SortFunc(r.Outputs, func(a, b outcome) int { return slices.Compare(a.Witness.Totals, b.Witness.Totals) })
	for i, end := range s.ends {
		b := bounds{end, r.Outputs[0].Witness, r.Outputs[0].Witness}
		for _, o := range r.Outputs {
			if o.Witness.Totals[i] < b.Min.Totals[i] {
				b.Min = o.Witness
			}
			if o.Witness.Totals[i] > b.Max.Totals[i] {
				b.Max = o.Witness
			}
		}
		r.Bounds = append(r.Bounds, b)
	}
	r.Plan = s.plan(leaves)
	return r, nil
}
