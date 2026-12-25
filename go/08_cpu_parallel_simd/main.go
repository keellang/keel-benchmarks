package main

import (
	"fmt"
	"math"
	"os"
	"runtime"
	"strconv"
	"sync"
	"time"
)

func sm(x uint64) uint64 {
	z := x + 0x9e3779b97f4a7c15
	z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
	z = (z ^ (z >> 27)) * 0x94d049bb133111eb
	return z ^ (z >> 31)
}

func ck(c uint64, rounds uint64) uint64 {
	a, b := sm(c*2+1), sm(c*2+2)
	x, y := .5+float64(float64(c%17)*.125), 1+float64(float64(c%13)*.25)
	for r := uint64(0); r < rounds; r++ {
		a = (a + 0x9e3779b97f4a7c15) ^ r
		b = (b + 0x517cc1b727220a95) ^ (r*3 + 1)
		x = float64(x*1.0001220703125) + .0078125
		y = float64(y*.9998779296875) - .00390625
	}
	return sm(a ^ b ^ math.Float64bits(x) ^ math.Float64bits(y) ^ c)
}

type job struct {
	n      int
	rounds uint64
	aw     int
}

type pool struct {
	workers int
	jobs    []chan job
	out     []uint64
	done    sync.WaitGroup
	exit    sync.WaitGroup
}

func newPool(workers int) *pool {
	p := &pool{
		workers: workers,
		jobs:    make([]chan job, workers),
		out:     make([]uint64, workers),
	}
	for k := 1; k < workers; k++ {
		ch := make(chan job, 1)
		p.jobs[k] = ch
		p.exit.Add(1)
		go func(idx int, c <-chan job) {
			defer p.exit.Done()
			for j := range c {
				var acc uint64
				if idx < j.aw {
					lo := j.n * idx / j.aw
					hi := j.n * (idx + 1) / j.aw
					for i := lo; i < hi; i++ {
						acc ^= ck(uint64(i), j.rounds)
					}
				}
				p.out[idx] = acc
				p.done.Done()
			}
		}(k, ch)
	}
	return p
}

func (p *pool) run(n int, rounds uint64) uint64 {
	aw := p.workers
	if n < aw {
		aw = n
	}
	if aw < 1 {
		aw = 1
	}
	if aw <= 1 {
		var acc uint64
		for i := 0; i < n; i++ {
			acc ^= ck(uint64(i), rounds)
		}
		return acc
	}
	p.done.Add(aw - 1)
	j := job{n: n, rounds: rounds, aw: aw}
	for k := 1; k < aw; k++ {
		p.jobs[k] <- j
	}
	var acc0 uint64
	hi0 := n / aw
	for i := 0; i < hi0; i++ {
		acc0 ^= ck(uint64(i), rounds)
	}
	p.out[0] = acc0
	p.done.Wait()
	var total uint64
	for k := 0; k < aw; k++ {
		total ^= p.out[k]
	}
	return total
}

func (p *pool) close() {
	for k := 1; k < p.workers; k++ {
		close(p.jobs[k])
	}
	p.exit.Wait()
}

func main() {
	arg := func(i, d int) int {
		if len(os.Args) > i {
			v, e := strconv.Atoi(os.Args[i])
			if e == nil {
				return v
			}
		}
		return d
	}
	w, r, n, rounds := arg(1, 1), arg(2, 3), arg(3, 128), uint64(arg(4, 256))
	workers := runtime.GOMAXPROCS(0)
	if workers > n && n > 0 {
		workers = n
	}
	if workers > 64 {
		workers = 64
	}
	if workers < 1 {
		workers = 1
	}
	p := newPool(workers)
	defer p.close()
	for i := 0; i < w; i++ {
		p.run(n, rounds)
	}
	var z uint64
	for i := 0; i < r; i++ {
		t := time.Now()
		z = p.run(n, rounds)
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", z)
}
