package main

import "math/big"

// For a continuously active producer the number of closed windows never
// decreases. With independent producers, a tagged delivery is late exactly
// when every producer has passed the corresponding mark before that delivery.
func (s *stream) marginals() (*exposure, error) {
	var first [sources][windows]int
	total := big.NewInt(1)
	consumed := 0
	for p := 0; p < s.n; p++ {
		n := len(s.actions[p])
		for i, e := range s.actions[p] {
			if e.requires != (cursor{}) || s.closed[p][i+1] == idle {
				return s.losses()
			}
		}
		offset := 0
		for w := range s.ends {
			for offset <= n && int(s.closed[p][offset]) <= w {
				offset++
			}
			first[p][w] = offset
		}
		total.Mul(total, new(big.Int).Binomial(int64(consumed+n), int64(n)))
		consumed += n
	}
	r := &exposure{Schedules: total, Dropped: make(map[string]*big.Int), Method: "split"}
	for p := 0; p < s.n; p++ {
		for i, e := range s.actions[p] {
			if e.bucket < 0 {
				continue
			}
			hits := new(big.Int)
			r.Dropped[e.name] = hits
			if first[p][e.bucket] > i {
				continue
			}
			var limits cursor
			possible := true
			for q := 0; q < s.n; q++ {
				threshold := first[q][e.bucket]
				if threshold > len(s.actions[q]) {
					possible = false
					break
				}
				limits[q] = uint8(threshold)
			}
			if possible {
				s.countSplits(p, i, limits, hits, r)
			}
		}
	}
	return r, nil
}

// Pascal coefficients through 64 fit a uint64. Products and sums may not.
var binomial = func() [maxActions + 1][maxActions + 1]uint64 {
	var table [maxActions + 1][maxActions + 1]uint64
	for n := 0; n <= maxActions; n++ {
		table[n][0], table[n][n] = 1, 1
		for k := 1; k < n; k++ {
			table[n][k] = table[n-1][k-1] + table[n-1][k]
		}
	}
	return table
}()

// Initially just the tagged chain, split around the specified delivery.
// Adding another chain of n actions with k before the tag creates independent
// shuffles on either side. Merge partial counts by total prefix length.
func (s *stream) countSplits(p, i int, limits cursor, hits *big.Int, r *exposure) {
	var a, b [maxActions + 1]big.Int
	prev, next := &a, &b
	prev[i].SetInt64(1)
	before, after := i, len(s.actions[p])-1-i
	lower := i
	var term, coef big.Int
	r.States++
	for q := 0; q < s.n; q++ {
		if q == p {
			continue
		}
		n, required := len(s.actions[q]), int(limits[q])
		for j := lower + required; j <= before+n; j++ {
			next[j].SetUint64(0)
		}
		for j := lower; j <= before; j++ {
			for k := required; k <= n; k++ {
				term.Mul(&prev[j], coef.SetUint64(binomial[j+k][k]))
				term.Mul(&term, coef.SetUint64(binomial[after+before-j+n-k][n-k]))
				next[j+k].Add(&next[j+k], &term)
				r.Transitions++
			}
		}
		lower += required
		before += n
		prev, next = next, prev
		r.States += before - lower + 1
	}
	for j := lower; j <= before; j++ {
		hits.Add(hits, &prev[j])
	}
}
