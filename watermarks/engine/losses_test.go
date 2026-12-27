package main

import (
	"math/big"
	"testing"
)

func TestExposureAgainstAllPaths(t *testing.T) {
	for _, file := range []string{"../delayed.json", "medium.json"} {
		s := fixture(t, file)
		result, err := s.losses()
		if err != nil {
			t.Fatal(err)
		}
		var total int64
		late := map[string]int64{}
		var visit func(state, path, int)
		visit = func(at state, order path, depth int) {
			if depth == s.size {
				total++
				for _, id := range s.replay(order).Dropped {
					late[id]++
				}
				return
			}
			for p := 0; p < s.n; p++ {
				if next, ok := s.step(at, p); ok {
					visit(next, order.append(depth, p), depth+1)
				}
			}
		}
		visit(state{}, path{}, 0)
		if result.Schedules.Cmp(big.NewInt(total)) != 0 {
			t.Fatal("wrong schedule count")
		}
		for _, events := range s.actions {
			for _, e := range events {
				if e.bucket >= 0 && result.Dropped[e.name].Cmp(big.NewInt(late[e.name])) != 0 {
					t.Fatal("wrong marginal", e.name)
				}
			}
		}
	}
}

func TestExposureLargeCounts(t *testing.T) {
	s := fixture(t, "stress.json")
	result, err := s.losses()
	if err != nil {
		t.Fatal(err)
	}
	if result.Schedules.BitLen() <= 64 {
		t.Fatal("expected wide count")
	}
	for name, v := range result.Dropped {
		if name == "ship-correction" || name == "return-correction" || name == "fees-correction" {
			// Its own mark must precede its second event, but another source
			// can leave window one open. Check that both outcomes occur.
			if v.Sign() <= 0 || v.Cmp(result.Schedules) >= 0 {
				t.Fatal(name, v)
			}
		} else if v.Sign() != 0 {
			t.Fatal(name, v)
		}
	}
}
func TestExposureDependencyAndZero(t *testing.T) {
	s, err := compile([]byte(`{"ends":[1],"producers":{"a":[["x","mark",1],["z","data",0,0]],"b":[["y","idle"]]},"before":[["x","y"]],"fences":[["z","y",1]]}`))
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.losses()
	if err != nil || r.Schedules.Int64() != 2 || r.Dropped["z"].Int64() != 1 {
		t.Fatal(r, err)
	}
}
