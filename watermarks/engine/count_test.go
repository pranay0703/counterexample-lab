package main

import (
	"encoding/json"
	"math/big"
	"strings"
	"testing"
)

func TestCountStress(t *testing.T) {
	s := fixture(t, "stress.json")
	r, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	// Every source has 12 events. With no cross-chain edges, all four-chain
	// shuffles count, and by symmetry the orders producer finishes second
	// action last in exactly one quarter of them, preventing all late drops.
	want := big.NewInt(1)
	for n := int64(12); n <= 48; n += 12 {
		want.Mul(want, new(big.Int).Binomial(n, 12))
	}
	if r.Schedules.Cmp(want) != 0 || len(r.Outputs) != 8 || new(big.Int).Lsh(r.Lossless, 2).Cmp(want) != 0 {
		t.Fatal(r.Schedules, len(r.Outputs), r.Lossless)
	}
}

func TestCountDemo(t *testing.T) {
	s := fixture(t, "../delayed.json")
	r, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	if r.Schedules.String() != "56" || r.Lossless.String() != "4" || len(r.Outputs) != 6 {
		t.Fatal(r)
	}
	for i, n := range []int64{30, 5, 1, 4, 12, 4} {
		if r.Outputs[i].Count.Cmp(big.NewInt(n)) != 0 {
			t.Fatal(r.Outputs[i])
		}
	}
}

func TestWitnessSelectionDeterministic(t *testing.T) {
	s := fixture(t, "medium.json")
	a, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	b, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	x, _ := json.Marshal(a)
	y, _ := json.Marshal(b)
	if string(x) != string(y) {
		t.Fatal("report changed on replay")
	}
}

func TestCycle(t *testing.T) {
	s, err := compile([]byte(`{"ends":[5],"producers":{"p":[["x","idle"],["y","resume"]]},"before":[["y","x"]]}`))
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.solve(); err == nil || !strings.Contains(err.Error(), "cyclic") {
		t.Fatal(err)
	}
}
