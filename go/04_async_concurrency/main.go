package main

import (
	"context"
	"fmt"
	"os"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

func mix64(x uint64) uint64 {
	z := x + 0x9e3779b97f4a7c15
	z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
	z = (z ^ (z >> 27)) * 0x94d049bb133111eb
	return z ^ (z >> 31)
}

func runOnce(msgsPerProd uint64, cancelWaves int) uint64 {
	ch := make(chan uint64, 64)
	var mu sync.Mutex
	var totalCount uint64
	var cancelled atomic.Uint64
	var totalXor atomic.Uint64

	var pwg sync.WaitGroup
	pwg.Add(4)
	for pid := uint64(0); pid < 4; pid++ {
		go func(id uint64) {
			defer pwg.Done()
			for i := uint64(0); i < msgsPerProd; i++ {
				ch <- mix64(id*1000000 + i)
			}
		}(pid)
	}
	go func() {
		pwg.Wait()
		close(ch)
	}()

	var cwg sync.WaitGroup
	cwg.Add(4)
	for c := 0; c < 4; c++ {
		go func() {
			defer cwg.Done()
			var lx uint64
			var lc uint64
			for v := range ch {
				lx ^= v
				lc++
				if (lc & 15) == 0 {
					mu.Lock()
					totalCount += 16
					mu.Unlock()
				}
			}
			if rem := lc & 15; rem > 0 {
				mu.Lock()
				totalCount += rem
				mu.Unlock()
			}
			for {
				old := totalXor.Load()
				if totalXor.CompareAndSwap(old, old^lx) {
					break
				}
			}
		}()
	}
	cwg.Wait()

	for w := 0; w < cancelWaves; w++ {
		ctx, cancel := context.WithCancel(context.Background())
		var wwg sync.WaitGroup
		wwg.Add(2)
		for k := 0; k < 2; k++ {
			go func() {
				defer wwg.Done()
				defer cancelled.Add(1)
				<-ctx.Done()
			}()
		}
		cancel()
		wwg.Wait()
	}

	return totalXor.Load() ^ mix64(totalCount) ^ mix64(cancelled.Load()*997)
}

func argInt(idx, def int) int {
	if len(os.Args) > idx {
		if v, err := strconv.Atoi(os.Args[idx]); err == nil {
			return v
		}
	}
	return def
}

func main() {
	warmup := argInt(1, 1)
	runs := argInt(2, 3)
	msgsPerProd := uint64(argInt(3, 5000))
	cancelWaves := argInt(4, 100)
	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce(msgsPerProd, cancelWaves)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		last = runOnce(msgsPerProd, cancelWaves)
		ms := float64(time.Since(t0).Nanoseconds()) / 1e6
		fmt.Printf("RUN_MS=%.6f\n", ms)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
