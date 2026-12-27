package main

import (
	"os"
	"testing"
)

func fixture(t *testing.T, name string) *stream {
	t.Helper()
	input, err := os.ReadFile(name)
	if err != nil {
		t.Fatal(err)
	}
	s, err := compile(input)
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func TestResumeCannotReopen(t *testing.T) {
	s := fixture(t, "../delayed.json")
	var st state
	for _, name := range []string{"pause", "advance", "back", "high", "low", "refund", "first", "last"} {
		var ok bool
		st, ok = s.step(st, int(s.ids[name].source))
		if !ok {
			t.Fatal(name)
		}
	}
	if st.sums != (totals{}) || !st.lost || st.closed != 2 {
		t.Fatal(st)
	}
}

func TestRecordAtWindowBoundary(t *testing.T) {
	s, err := compile([]byte(`{"ends":[5,10],"producers":{"p":[["a","mark",5],["b","data",5,-9],["c","data",4,0]]}}`))
	if err != nil {
		t.Fatal(err)
	}
	st := state{}
	for range 3 {
		st, _ = s.step(st, 0)
	}
	if !st.lost || st.sums != (totals{0, -9}) {
		t.Fatal(st)
	}
}

func TestBadInput(t *testing.T) {
	for _, raw := range []string{
		`{"ends":[1],"producers":{"p":[["a","idle"]]},"fences":null}`,
		`{"ends":[null],"producers":{"p":[["a","idle"]]}}`,
		`{"ends":[2],"producers":{"p":[["a","idle"],["b","data",1,2]]}}`,
		`{"ends":[2],"producers":{"p":[["a","mark",2],["b","mark",1]]}}`,
		`{"ends":[2],"producers":{"p":[["a","mark",2],["a","idle"]]}}`,
		`{"ends":[2],"producers":{"p":[["a","data",0,1.0]]}}`,
		`{"ends":[2],"producers":{"p":[["a","idle"]]},"before":[["a","z"]]}`,
		`{"ends":[2],"producers":{"p":[["a","idle"]]}} {}`,
	} {
		if _, err := compile([]byte(raw)); err == nil {
			t.Error(raw)
		}
	}
}
