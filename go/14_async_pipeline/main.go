package main

import (
	"fmt"
	"os"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

func sm64(x uint64) uint64 {
	z := x + 0x9e3779b97f4a7c15
	z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
	z = (z ^ (z >> 27)) * 0x94d049bb133111eb
	return z ^ (z >> 31)
}

func pipelinePhase(numProds, numCons, totalMsgs, window int, slowCons bool) uint64 {
	ch := make(chan uint64, window+16)
	credits := make(chan struct{}, window+16)
	for i := 0; i < window; i++ {
		credits <- struct{}{}
	}
	var doneProds, recvCnt atomic.Int64
	var sumMu sync.Mutex
	var recvSum, recvSq uint64
	var pwg, cwg sync.WaitGroup

	for pid := 0; pid < numProds; pid++ {
		pwg.Add(1)
		go func(id int) {
			defer pwg.Done()
			for idx := id; idx < totalMsgs; idx += numProds {
				if _, ok := <-credits; !ok {
					break
				}
				ch <- sm64(uint64(idx)*17 + 1)
			}
			if doneProds.Add(1) == int64(numProds) {
				close(ch)
			}
		}(pid)
	}
	for cid := 0; cid < numCons; cid++ {
		cwg.Add(1)
		go func(id int) {
			defer cwg.Done()
			var lc int64
			var ls, lsq uint64
			for v := range ch {
				w := v
				if slowCons && id == 0 {
					for s := 0; s < 16; s++ {
						w = sm64(w)
					}
				}
				lc++
				ls += v
				lsq += v * v
				if (w & 1024) == ^uint64(0) {
					panic("impossible")
				}
				credits <- struct{}{}
			}
			recvCnt.Add(lc)
			sumMu.Lock()
			recvSum += ls
			recvSq += lsq
			sumMu.Unlock()
		}(cid)
	}
	pwg.Wait()
	cwg.Wait()
	close(credits)
	got := recvCnt.Load()
	if got != int64(totalMsgs) {
		panic(fmt.Sprintf("count mismatch: %d != %d", got, totalMsgs))
	}
	return sm64(uint64(got)) + recvSum + recvSq*3
}

func cancelStormPhase(waves, tpw int) uint64 {
	var defers atomic.Int64
	for w := 0; w < waves; w++ {
		gate := make(chan struct{})
		var wg sync.WaitGroup
		for t := 0; t < tpw; t++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				defer func() { defers.Add(1) }()
				<-gate
			}()
		}
		close(gate)
		wg.Wait()
	}
	got := defers.Load()
	if got != int64(waves*tpw) {
		panic("defer mismatch")
	}
	return sm64(uint64(got)*997 + uint64(waves))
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
	warmup := atoiDef(args, 0, 0)
	runs := atoiDef(args, 1, 3)
	total := atoiDef(args, 2, 4096)
	window := atoiDef(args, 3, 64)
	waves := atoiDef(args, 4, 50)

	var last uint64
	for w := 0; w < warmup; w++ {
		h1 := pipelinePhase(8, 8, total, window, false)
		h2 := pipelinePhase(8, 8, total/2, window, true)
		h3 := cancelStormPhase(waves, 8)
		last = sm64(h1) + sm64(h2)*3 + h3
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		h1 := pipelinePhase(8, 8, total, window, false)
		t1 := time.Now()
		h2 := pipelinePhase(8, 8, total/2, window, true)
		t2 := time.Now()
		h3 := cancelStormPhase(waves, 8)
		t3 := time.Now()
		last = sm64(h1) + sm64(h2)*3 + h3
		fmt.Printf("PHASE_MS=balanced=%.6f\n", float64(t1.Sub(t0).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=slow_cons=%.6f\n", float64(t2.Sub(t1).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=cancel_storm=%.6f\n", float64(t3.Sub(t2).Nanoseconds())/1e6)
		fmt.Printf("RUN_MS=%.6f\n", float64(t3.Sub(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
