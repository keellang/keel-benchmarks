package main

import (
	"fmt"
	"os"
	"runtime"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

const (
	fnvOffset uint64 = 0xcbf29ce484222325
	fnvPrime  uint64 = 1099511628211
)

func fnvMix(h, v uint64) uint64 { return (h ^ v) * fnvPrime }

func burn(seed, iters int64) uint64 {
	z := uint64(seed) + 0x9e3779b97f4a7c15
	for i := int64(0); i < iters; i++ {
		z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
		z = (z ^ (z >> 27)) * 0x94d049bb133111eb
		z = z ^ (z >> 31)
	}
	return z
}

func buildCosts(n int, baseIters int64, mode int) []int64 {
	total := int64(n) * baseIters
	heavyN := n
	heavyTotal := total
	if mode == 1 {
		heavyN = (n + 9) / 10
		heavyTotal = (total * 55) / 100
	} else if mode == 2 {
		if n < 4 {
			heavyN = n
		} else {
			heavyN = 4
		}
		heavyTotal = (total * 75) / 100
	}
	lightN := n - heavyN
	lightTotal := total - heavyTotal
	hEach := int64(1)
	if heavyN > 0 {
		hEach = heavyTotal / int64(heavyN)
	}
	lEach := int64(1)
	if lightN > 0 {
		lEach = lightTotal / int64(lightN)
	}
	rem := total - (hEach*int64(heavyN) + lEach*int64(lightN))
	out := make([]int64, n)
	for i := 0; i < n; i++ {
		raw := lEach
		if i < heavyN {
			raw = hEach
		}
		c := raw
		if i == 0 {
			c += rem
		}
		if c < 1 {
			c = 1
		}
		out[i] = c
	}
	return out
}

func runFlat(workers int, costs []int64) uint64 {
	n := len(costs)
	out := make([]uint64, n)
	var next atomic.Int64
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for {
				i := int(next.Add(1) - 1)
				if i >= n {
					return
				}
				out[i] = burn(int64(i), costs[i])
			}
		}()
	}
	wg.Wait()
	h := fnvOffset
	for _, v := range out {
		h = fnvMix(h, v)
	}
	return h
}

func runNested(workers, groups, innerN int, baseIters int64) uint64 {
	out := make([]uint64, groups)
	var next atomic.Int64
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for {
				g := int(next.Add(1) - 1)
				if g >= groups {
					return
				}
				var sum uint64
				for x := 0; x < innerN; x++ {
					sum += burn(int64(g)*1000+int64(x), baseIters)
				}
				out[g] = sum
			}
		}()
	}
	wg.Wait()
	h := fnvOffset
	for _, v := range out {
		h = fnvMix(h, v)
	}
	return h
}

func atoiDef(args []string, idx, def int) int {
	if len(args) > idx {
		if v, err := strconv.Atoi(args[idx]); err == nil {
			return v
		}
	}
	return def
}

func main() {
	args := os.Args[1:]
	warmup := atoiDef(args, 0, 1)
	runs := atoiDef(args, 1, 3)
	n := atoiDef(args, 2, 256)
	baseIters := int64(atoiDef(args, 3, 64))
	workers := runtime.NumCPU()
	if workers > 64 {
		workers = 64
	}
	cUnif := buildCosts(n, baseIters, 0)
	cMod := buildCosts(n, baseIters, 1)
	cHeavy := buildCosts(n, baseIters, 2)
	groups := 16
	innerN := n / 16
	if innerN < 16 {
		innerN = 16
	}

	var last uint64
	for w := 0; w < warmup; w++ {
		h1 := runFlat(workers, cUnif)
		h2 := runFlat(workers, cMod)
		h3 := runFlat(workers, cHeavy)
		h4 := runNested(workers, groups, innerN, baseIters)
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvOffset, h1), h2), h3), h4)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		h1 := runFlat(workers, cUnif)
		t1 := time.Now()
		h2 := runFlat(workers, cMod)
		t2 := time.Now()
		h3 := runFlat(workers, cHeavy)
		t3 := time.Now()
		h4 := runNested(workers, groups, innerN, baseIters)
		t4 := time.Now()
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvOffset, h1), h2), h3), h4)
		fmt.Printf("PHASE_MS=uniform=%.6f\n", float64(t1.Sub(t0).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=mod_skew=%.6f\n", float64(t2.Sub(t1).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=heavy_skew=%.6f\n", float64(t3.Sub(t2).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=nested=%.6f\n", float64(t4.Sub(t3).Nanoseconds())/1e6)
		fmt.Printf("RUN_MS=%.6f\n", float64(t4.Sub(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
