package main

import (
	"fmt"
	"os"
	"strconv"
	"sync/atomic"
	"time"
)

const (
	fnvOffset uint64 = 0xcbf29ce484222325
	fnvPrime  uint64 = 1099511628211
)

func fnvMix(h, v uint64) uint64 { return (h ^ v) * fnvPrime }

func directStep(x, k uint64) uint64 { return x*(k+3) + (x >> 2) ^ (k * 17) }
func phaseDirect(n int) uint64 {
	acc := uint64(17)
	for i := 0; i < n; i++ {
		acc = directStep(acc, uint64(i))
	}
	return acc
}

func makeAdderClosure(base uint64) func(uint64) uint64 {
	bias := base*7 + 3
	return func(x uint64) uint64 { return (x*3 + bias) ^ (x >> 1) }
}
func phaseClosure(n int) uint64 {
	f := makeAdderClosure(11)
	acc := uint64(17)
	for i := 0; i < n; i++ {
		acc = f(acc + uint64(i&255))
	}
	return acc
}

func phaseMegamorphic(n int) uint64 {
	tbl := [8]func(uint64, uint64) uint64{
		func(a, b uint64) uint64 { return a + b*3 },
		func(a, b uint64) uint64 { return (a^b)*5 + 1 },
		func(a, b uint64) uint64 { return a - b + (a >> 3) },
		func(a, b uint64) uint64 { return (a * 7) ^ (b + 13) },
		func(a, b uint64) uint64 { return (a + 19) ^ (b * 11) },
		func(a, b uint64) uint64 { return (a + (b >> 1)) * 9 },
		func(a, b uint64) uint64 { return (a ^ (b << 2)) + 29 },
		func(a, b uint64) uint64 { return a*13 - b*2 },
	}
	acc := uint64(17)
	for i := 0; i < n; i++ {
		acc = tbl[i&7](acc, uint64(i))
	}
	return acc
}

func cleanupWork(x uint64, doPanic bool, c *atomic.Int64) uint64 {
	defer c.Add(1)
	if doPanic {
		panic("low_freq_err")
	}
	return x*5 + 1
}

func phaseCleanup(n, errPeriod int) uint64 {
	var c atomic.Int64
	acc := uint64(17)
	errs := uint64(0)
	for i := 0; i < n; i++ {
		if errPeriod > 0 && (i%errPeriod) == 0 {
			func() {
				defer func() {
					if recover() != nil {
						errs++
						acc += uint64(i)
					}
				}()
				acc = cleanupWork(acc, true, &c)
			}()
		} else {
			acc = cleanupWork(acc, false, &c)
		}
	}
	return fnvMix(fnvMix(acc, uint64(c.Load())), errs)
}

func mutualLocal(depth int, seed uint64) uint64 {
	k1 := seed + 3
	k2 := seed * 5
	var evenF, oddF func(int) uint64
	evenF = func(n int) uint64 {
		if n == 0 {
			return k1
		}
		return oddF(n-1) + uint64(n)
	}
	oddF = func(n int) uint64 {
		if n == 0 {
			return k2
		}
		return evenF(n-1) ^ uint64(n)
	}
	return evenF(depth) + oddF(depth-1)
}

func phaseMutual(iters int) uint64 {
	acc := uint64(0)
	for i := 0; i < iters; i++ {
		acc = fnvMix(acc, mutualLocal(120, uint64(i&63)))
	}
	return acc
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
	n := atoiDef(args, 2, 50000)
	errN := n / 10
	mutIters := n / 50

	var last uint64
	for w := 0; w < warmup; w++ {
		h1, h2, h3 := phaseDirect(n), phaseClosure(n), phaseMegamorphic(n)
		h4, h5 := phaseCleanup(errN, 100), phaseMutual(mutIters)
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvOffset, h1), h2), h3), h4), h5)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		h1 := phaseDirect(n)
		t1 := time.Now()
		h2 := phaseClosure(n)
		t2 := time.Now()
		h3 := phaseMegamorphic(n)
		t3 := time.Now()
		h4 := phaseCleanup(errN, 100)
		t4 := time.Now()
		h5 := phaseMutual(mutIters)
		t5 := time.Now()
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvOffset, h1), h2), h3), h4), h5)
		fmt.Printf("PHASE_MS=direct=%.6f\n", float64(t1.Sub(t0).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=closure=%.6f\n", float64(t2.Sub(t1).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=megamorphic=%.6f\n", float64(t3.Sub(t2).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=cleanup=%.6f\n", float64(t4.Sub(t3).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=mutual=%.6f\n", float64(t5.Sub(t4).Nanoseconds())/1e6)
		fmt.Printf("RUN_MS=%.6f\n", float64(t5.Sub(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
