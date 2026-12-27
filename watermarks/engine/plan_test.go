package main

import (
	"slices"
	"testing"
)

func TestMinimumFenceSet(t *testing.T) {
	s := fixture(t, "../delayed.json")
	r, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	p := r.Plan.(solution)
	if p.Plans.Cyclic != 92 || !slices.Equal(p.Selected, []int{0, 1}) || p.Cost != 4 || p.Schedules.String() != "4" || len(p.Tests) != 2 {
		t.Fatal(p)
	}
	for _, test := range p.Tests {
		if len(test.Loss.Dropped) == 0 {
			t.Fatal("a redundant fence survived")
		}
	}
}

func TestZeroValueLoss(t *testing.T) {
	s, err := compile([]byte(`{"ends":[5],"producers":{"p":[["x","mark",5],["y","data",1,0]]},"fences":[["x","y",1],["y","x",2]]}`))
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	p := r.Plan.(impossible)
	if p.Plans.Cyclic != 2 || len(p.Conflicts) != 1 || !slices.Equal(p.Conflicts[0].Satisfied, []int{0}) || !slices.Equal(p.Conflicts[0].Loss.Dropped, []string{"y"}) {
		t.Fatal(p)
	}
}

func TestFenceTiesAndSelfLoops(t *testing.T) {
	s, err := compile([]byte(`{"ends":[5],"producers":{"p":[["x","mark",5]],"q":[["a","mark",5],["y","data",1,3]]},"fences":[["y","x",1],["y","x",1],["a","a",1]]}`))
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.solve()
	if err != nil {
		t.Fatal(err)
	}
	p := r.Plan.(solution)
	if p.Plans.Cyclic != 4 || p.Schedules.String() != "1" || !slices.Equal(p.Selected, []int{0}) {
		t.Fatal(p)
	}
}
