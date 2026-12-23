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
func ck(c uint64) uint64 {
	a, b := sm(c*2+1), sm(c*2+2)
	x, y := .5+float64(c%17)*.125, 1+float64(c%13)*.25
	for r := uint64(0); r < 256; r++ {
		a = a + 0x9e3779b97f4a7c15 ^ r
		b = b + 0x517cc1b727220a95 ^ (r*3 + 1)
		x = x*1.0001220703125 + .0078125
		y = y*.9998779296875 - .00390625
	}
	return sm(a ^ b ^ math.Float64bits(x) ^ math.Float64bits(y) ^ c)
}
func run(n int) uint64 {
	workers := runtime.GOMAXPROCS(0)
	if workers > n {
		workers = n
	}
	if workers > 64 {
		workers = 64
	}
	if workers < 1 {
		workers = 1
	}
	var w sync.WaitGroup
	ch := make(chan uint64, workers)
	for k := 0; k < workers; k++ {
		w.Add(1)
		go func(k int) {
			defer w.Done()
			var x uint64
			for c := n * k / workers; c < n*(k+1)/workers; c++ {
				x ^= ck(uint64(c))
			}
			ch <- x
		}(k)
	}
	w.Wait()
	close(ch)
	var x uint64
	for v := range ch {
		x ^= v
	}
	return x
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
	w, r, n := arg(1, 1), arg(2, 3), arg(3, 128)
	for i := 0; i < w; i++ {
		run(n)
	}
	var z uint64
	for i := 0; i < r; i++ {
		t := time.Now()
		z = run(n)
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", z)
}
