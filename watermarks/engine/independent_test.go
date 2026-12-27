package main

import (
	"encoding/json"
	"fmt"
	"math/rand"
	"testing"
)

func compareExposure(t *testing.T, s *stream, split bool) {
	t.Helper()
	want, err := s.losses()
	if err != nil {
		t.Fatal(err)
	}
	got, err := s.marginals()
	if err != nil {
		t.Fatal(err)
	}
	if (got.Method == "split") != split || got.Schedules.Cmp(want.Schedules) != 0 || len(got.Dropped) != len(want.Dropped) {
		t.Fatalf("bad dispatch or total: %+v", got)
	}
	for id, n := range want.Dropped {
		if got.Dropped[id] == nil || got.Dropped[id].Cmp(n) != 0 {
			t.Fatalf("%s: got %v, expected %s", id, got.Dropped[id], n)
		}
	}
}

func TestMultipleMarks(t *testing.T) {
	rng := rand.New(rand.NewSource(756))
	for trial := 0; trial < 240; trial++ {
		producers := map[string][][]any{}
		count := 1 + rng.Intn(4)
		for p := 0; p < count; p++ {
			mark, n := 0, 1+rng.Intn(6)
			name := fmt.Sprint(p)
			for i := 0; i < n; i++ {
				id := fmt.Sprintf("%d.%d", p, i)
				a := []any{id, "data", rng.Intn(6), 1}
				if rng.Intn(3) == 0 {
					mark += rng.Intn(5)
					a = []any{id, "mark", mark}
				}
				producers[name] = append(producers[name], a)
			}
		}
		data, err := json.Marshal(map[string]any{"ends": []int{1, 3, 6}, "producers": producers})
		if err != nil {
			t.Fatal(err)
		}
		s, err := compile(data)
		if err != nil {
			t.Fatal(err)
		}
		compareExposure(t, s, true)
	}
	compareExposure(t, fixture(t, "stress.json"), true)
}

func TestFallback(t *testing.T) {
	for _, text := range []string{
		`{"ends":[1],"producers":{"a":[["m","mark",1],["z","data",0,1]],"b":[["i","idle"],["r","resume"]]}}`,
		`{"ends":[1],"producers":{"a":[["m","mark",1],["z","data",0,1]],"b":[["b","mark",1]]},"before":[["z","b"]]}`,
	} {
		s, err := compile([]byte(text))
		if err != nil {
			t.Fatal(err)
		}
		compareExposure(t, s, false)
	}
}

func TestMarginalCountsBeyondMachineWord(t *testing.T) {
	// Four lanes, 16 actions each. Only the very first event in each lane
	// is a marker. The last delivery in every possible order is always late.
	producers := map[string][][]any{}
	for p := 0; p < 4; p++ {
		name := fmt.Sprint(p)
		producers[name] = [][]any{{name, "mark", 1}}
		for i := 1; i < 16; i++ {
			producers[name] = append(producers[name], []any{fmt.Sprintf("%s-%d", name, i), "data", 0, 1})
		}
	}
	data, err := json.Marshal(map[string]any{"ends": []int{1}, "producers": producers})
	if err != nil {
		t.Fatal(err)
	}
	s, err := compile(data)
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.marginals()
	if err != nil {
		t.Fatal(err)
	}
	if r.Dropped["0-15"].BitLen() <= 64 || r.Dropped["0-15"].Cmp(r.Schedules) >= 0 {
		t.Fatal("unexpected marginal")
	}
	compareExposure(t, s, true)
}

func TestBatchNoPartialResults(t *testing.T) {
	for _, mode := range []string{"--losses", "--marginals"} {
		results, err := batch(mode, []string{"medium.json", "stress.json"})
		if err != nil || len(results) != 2 || results[0].Schedules.Int64() != 25200 || results[1].Schedules.BitLen() <= 64 {
			t.Fatal("wrong batch results", err)
		}
		if partial, err := batch(mode, []string{"medium.json", "absent.json"}); err == nil || partial != nil {
			t.Fatal("expected batch failure")
		}
	}
}
