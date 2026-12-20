package main

import (
	"fmt"
	"os"
	"strconv"
	"time"
)

const (
	fnvOffset uint64 = 14695981039346656037
	fnvPrime  uint64 = 1099511628211
)

func fnvMix(h, v uint64) uint64 { return (h ^ v) * fnvPrime }

func xorshift64(s uint64) uint64 {
	s ^= s << 13
	s ^= s >> 7
	s ^= s << 17
	return s
}

func runSieve(limit int) uint64 {
	isComp := make([]byte, limit+1)
	for p := 2; p*p <= limit; p++ {
		if isComp[p] == 0 {
			for m := p * p; m <= limit; m += p {
				isComp[m] = 1
			}
		}
	}
	h := fnvOffset
	var count uint64
	for k := 2; k <= limit; k++ {
		if isComp[k] == 0 {
			count++
			h = fnvMix(h, uint64(k))
		}
	}
	return fnvMix(h, count)
}

func runMergeSort(n int) uint64 {
	a := make([]int64, n)
	b := make([]int64, n)
	st := uint64(0x123456789ABCDEF)
	for i := 0; i < n; i++ {
		st = xorshift64(st)
		a[i] = int64(st & 0x7FFFFFFF)
	}
	for width := 1; width < n; width *= 2 {
		for left := 0; left < n; left += width * 2 {
			mid := left + width
			if mid > n {
				mid = n
			}
			right := left + width*2
			if right > n {
				right = n
			}
			p, q, dst := left, mid, left
			for p < mid && q < right {
				if a[p] <= a[q] {
					b[dst] = a[p]
					p++
				} else {
					b[dst] = a[q]
					q++
				}
				dst++
			}
			for p < mid {
				b[dst] = a[p]
				p++
				dst++
			}
			for q < right {
				b[dst] = a[q]
				q++
				dst++
			}
			copy(a[left:right], b[left:right])
		}
	}
	h := fnvOffset
	for j := 0; j < n; j++ {
		if j > 0 && a[j-1] > a[j] {
			panic("sort")
		}
		if (j & 63) == 0 {
			h = fnvMix(h, uint64(a[j]))
		}
	}
	return fnvMix(h, uint64(a[n-1]))
}

type minHeap struct {
	k []int64
	v []int
}

func (hp *minHeap) push(key int64, val int) {
	idx := len(hp.k)
	hp.k = append(hp.k, key)
	hp.v = append(hp.v, val)
	for idx > 0 {
		par := (idx - 1) >> 1
		if hp.k[par] <= hp.k[idx] {
			break
		}
		hp.k[par], hp.k[idx] = hp.k[idx], hp.k[par]
		hp.v[par], hp.v[idx] = hp.v[idx], hp.v[par]
		idx = par
	}
}

func (hp *minHeap) pop() (int64, int) {
	tk, tv := hp.k[0], hp.v[0]
	n := len(hp.k) - 1
	lk, lv := hp.k[n], hp.v[n]
	hp.k = hp.k[:n]
	hp.v = hp.v[:n]
	if n > 0 {
		hp.k[0], hp.v[0] = lk, lv
		idx := 0
		for {
			l := idx*2 + 1
			if l >= n {
				break
			}
			r := l + 1
			best := l
			if r < n && hp.k[r] < hp.k[l] {
				best = r
			}
			if hp.k[idx] <= hp.k[best] {
				break
			}
			hp.k[idx], hp.k[best] = hp.k[best], hp.k[idx]
			hp.v[idx], hp.v[best] = hp.v[best], hp.v[idx]
			idx = best
		}
	}
	return tk, tv
}

func runDijkstra(vCount int) uint64 {
	const deg = 6
	to := make([]int, vCount*deg)
	wt := make([]int64, vCount*deg)
	st := uint64(0x517CC1B727220A95)
	for u := 0; u < vCount; u++ {
		for e := 0; e < deg; e++ {
			st = xorshift64(st)
			to[u*deg+e] = int((st & 0x7FFFFFFF) % uint64(vCount))
			st = xorshift64(st)
			wt[u*deg+e] = int64(((st & 0x7FFFFFFF) % 997) + 1)
		}
	}
	const inf int64 = 1_000_000_000_000
	dist := make([]int64, vCount)
	hp := minHeap{k: make([]int64, 0, 1024), v: make([]int, 0, 1024)}
	h := fnvOffset
	for sIdx := 0; sIdx < 4; sIdx++ {
		src := (sIdx * (vCount / 4)) % vCount
		for r := 0; r < vCount; r++ {
			dist[r] = inf
		}
		dist[src] = 0
		hp.k = hp.k[:0]
		hp.v = hp.v[:0]
		hp.push(0, src)
		for len(hp.k) > 0 {
			d, cur := hp.pop()
			if d <= dist[cur] {
				base := cur * deg
				for e := 0; e < deg; e++ {
					nxt := to[base+e]
					nd := d + wt[base+e]
					if nd < dist[nxt] {
						dist[nxt] = nd
						hp.push(nd, nxt)
					}
				}
			}
		}
		for _, d := range dist {
			if d < inf {
				h = fnvMix(h, uint64(d))
			}
		}
	}
	return h
}

func runOnce() uint64 {
	return runSieve(200000) ^ runMergeSort(65536) ^ runDijkstra(2048)
}

func atoi(idx, def int) int {
	if len(os.Args) > idx {
		if v, err := strconv.Atoi(os.Args[idx]); err == nil {
			return v
		}
	}
	return def
}

func main() {
	warmup := atoi(1, 1)
	reps := atoi(2, 5)
	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce()
	}
	for r := 0; r < reps; r++ {
		t0 := time.Now()
		last = runOnce()
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
