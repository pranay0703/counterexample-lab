// Command window-count analyzes bounded event-time streams without enumerating orders.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"

	"sort"
	"unicode/utf8"
)

const (
	sources    = 4
	windows    = 8
	maxActions = 64
)

type cursor [sources]uint8
type totals [windows]int64

// A location points to a producer's next action at a zero-based cursor.
type location struct{ source, offset uint8 }

func (l location) seen(p cursor) bool { return p[l.source] > l.offset }

type condition struct {
	first location
	bit   uint16
}
type event struct {
	name     string
	bucket   int // -1 for control events
	value    int64
	requires cursor
	checks   []condition
}

type stream struct {
	ends    []int
	actions [sources][]event
	// The local number of closed windows at each cursor. Idle is a sentinel.
	closed  [sources][]uint8
	n, size int
	costs   []int64
	ids     map[string]location
}

const idle = windows + 1

func integer(v any) (int, error) {
	x, ok := v.(json.Number)
	if ok {
		n, err := x.Int64()
		if err == nil && n >= -1e9 && n <= 1e9 {
			return int(n), nil
		}
	}
	return 0, fmt.Errorf("expected integer of magnitude at most one billion")
}

func compile(input []byte) (*stream, error) {
	if len(input) > 128<<10 || !utf8.Valid(input) {
		return nil, fmt.Errorf("expected at most 128 KiB of UTF-8 JSON")
	}
	var raw struct {
		Ends      []any
		Producers map[string][][]any
		Before    [][]any
		Fences    [][]any
	}
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(input, &fields); err != nil {
		return nil, err
	}
	for key, dst := range map[string]any{"ends": &raw.Ends, "producers": &raw.Producers, "before": &raw.Before, "fences": &raw.Fences} {
		if b, present := fields[key]; present {
			if string(b) == "null" {
				return nil, fmt.Errorf("%s cannot be null", key)
			}
			decoder := json.NewDecoder(bytes.NewReader(b))
			decoder.UseNumber()
			if err := decoder.Decode(dst); err != nil {
				return nil, fmt.Errorf("%s: %w", key, err)
			}
		}
	}
	if len(raw.Ends) < 1 || len(raw.Ends) > windows || len(raw.Producers) < 1 || len(raw.Producers) > sources || len(raw.Fences) > 12 {
		return nil, fmt.Errorf("expected 1..8 windows, 1..4 producers and up to 12 fences")
	}
	s := &stream{n: len(raw.Producers), ids: make(map[string]location)}
	last := 0
	for _, v := range raw.Ends {
		x, err := integer(v)
		if err != nil || x <= last {
			return nil, fmt.Errorf("ends must be strictly increasing positive integers up to one billion")
		}
		s.ends = append(s.ends, x)
		last = x
	}
	names := make([]string, 0, s.n)
	for name := range raw.Producers {
		names = append(names, name)
	}
	sort.Strings(names)
	for i, name := range names {
		if err := s.chain(i, raw.Producers[name]); err != nil {
			return nil, fmt.Errorf("producer %q: %w", name, err)
		}
	}
	for _, edge := range raw.Before {
		if len(edge) != 2 {
			return nil, fmt.Errorf("expected a dependency pair")
		}
		a, b, err := s.edge(edge)
		if err != nil {
			return nil, err
		}
		required := &s.actions[b.source][b.offset].requires
		required[a.source] = max(required[a.source], a.offset+1)
	}
	for i, f := range raw.Fences {
		if len(f) != 3 {
			return nil, fmt.Errorf("expected a fence triple")
		}
		a, b, err := s.edge(f)
		if err != nil {
			return nil, err
		}
		cost, err := integer(f[2])
		if err != nil || cost <= 0 {
			return nil, fmt.Errorf("invalid fence cost")
		}
		ev := &s.actions[b.source][b.offset]
		ev.checks = append(ev.checks, condition{a, 1 << i})
		s.costs = append(s.costs, int64(cost))
	}
	return s, nil
}

func (s *stream) edge(edge []any) (location, location, error) {
	x, _ := edge[0].(string)
	y, _ := edge[1].(string)
	a, ok := s.ids[x]
	b, valid := s.ids[y]
	if !ok || !valid {
		return a, b, fmt.Errorf("edge references an unknown event")
	}
	return a, b, nil
}

func (s *stream) chain(source int, actions [][]any) error {
	if len(actions) == 0 || s.size+len(actions) > maxActions {
		return fmt.Errorf("expected nonempty producers and at most %d actions", maxActions)
	}
	s.size += len(actions)
	s.closed[source] = []uint8{0}
	mark := 0
	active := true
	for offset, raw := range actions {
		if len(raw) < 2 {
			return fmt.Errorf("expected [id, kind, ...]")
		}
		name, _ := raw[0].(string)
		if _, exists := s.ids[name]; exists || name == "" || utf8.RuneCountInString(name) > 50 {
			return fmt.Errorf("expected unique event names of 1..50 characters")
		}
		s.ids[name] = location{uint8(source), uint8(offset)}
		e := event{name: name, bucket: -1}
		switch {
		case raw[1] == "resume" && !active && len(raw) == 2:
			active = true
		case raw[1] == "idle" && active && len(raw) == 2:
			active = false
		case raw[1] == "mark" && active && len(raw) == 3:
			m, err := integer(raw[2])
			if err != nil || m < mark {
				return fmt.Errorf("invalid mark %q", name)
			}
			mark = m
		case raw[1] == "data" && active && len(raw) == 4:
			t, err := integer(raw[2])
			value, err2 := integer(raw[3])
			if err != nil || err2 != nil || t < 0 || t >= s.ends[len(s.ends)-1] {
				return fmt.Errorf("invalid record %q", name)
			}
			e.bucket = sort.SearchInts(s.ends, t+1)
			e.value = int64(value)
		default:
			return fmt.Errorf("invalid action %q", name)
		}
		closed := uint8(idle)
		if active {
			closed = uint8(sort.SearchInts(s.ends, mark+1))
		}
		s.closed[source] = append(s.closed[source], closed)
		s.actions[source] = append(s.actions[source], e)
	}
	return nil
}

type state struct {
	pos    cursor
	sums   totals
	mask   uint16
	closed uint8
	lost   bool
}

// step takes a state by value. A dependency on action i is satisfied as
// soon as its producer's cursor exceeds i, irrespective of earlier ordering.
func (s *stream) step(st state, p int) (state, bool) {
	if int(st.pos[p]) >= len(s.actions[p]) {
		return st, false
	}
	e := &s.actions[p][st.pos[p]]
	for i, required := range e.requires {
		if st.pos[i] < required {
			return st, false
		}
	}
	for _, c := range e.checks {
		if c.first.seen(st.pos) {
			st.mask |= c.bit
		}
	}
	st.pos[p]++
	if e.bucket >= 0 {
		if e.bucket < int(st.closed) {
			st.lost = true
		} else {
			st.sums[e.bucket] += e.value
		}
	} else {
		frontier := uint8(idle)
		for i := 0; i < s.n; i++ {
			frontier = min(frontier, s.closed[i][st.pos[i]])
		}
		if frontier != idle {
			st.closed = max(st.closed, frontier)
		}
	}
	return st, true
}
