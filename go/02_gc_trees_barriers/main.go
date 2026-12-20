package main

import (
	"fmt"
	"os"
	"strconv"
	"time"
)

type Tree struct {
	left  *Tree
	right *Tree
	val   uint64
}

type Holder struct {
	tree  *Tree
	label string
	rev   uint64
}

func makeTree(depth int, seed uint64) *Tree {
	if depth <= 0 {
		return &Tree{val: seed}
	}
	return &Tree{
		left:  makeTree(depth-1, seed*3+1),
		right: makeTree(depth-1, seed*5+2),
		val:   (seed ^ uint64(depth)) & 0xFFFF,
	}
}

func checkTree(t *Tree) uint64 {
	if t.left == nil {
		return t.val
	}
	return checkTree(t.left) - checkTree(t.right) + t.val
}

func runOnce(maxDepth, barrierRounds int) uint64 {
	stretch := makeTree(maxDepth+1, 7)
	acc := checkTree(stretch)
	longLived := makeTree(maxDepth, 13)

	for depth := 4; depth <= maxDepth; depth += 2 {
		iters := 1 << (maxDepth - depth + 4)
		var chk uint64
		for i := 0; i < iters; i++ {
			chk += checkTree(makeTree(depth, uint64(i)))
		}
		acc = acc*31 + chk
	}

	const numHolders = 2048
	holders := make([]Holder, numHolders)
	for i := 0; i < numHolders; i++ {
		holders[i] = Holder{
			tree:  makeTree(3, uint64(i)),
			label: "h_" + strconv.Itoa(i),
			rev:   0,
		}
	}
	var sink uint64
	for p := 0; p < 16; p++ {
		sink ^= checkTree(makeTree(11, uint64(p)))
	}
	_ = sink

	for r := 0; r < barrierRounds; r++ {
		rs := strconv.Itoa(r)
		for k := 0; k < 128; k++ {
			idx := (r*37 + k*17) & (numHolders - 1)
			holders[idx].tree = makeTree(4, uint64(r*1000+k))
			holders[idx].label = "r" + rs + "_k" + strconv.Itoa(k)
			holders[idx].rev++
		}
	}

	hAcc := checkTree(longLived)
	for i := 0; i < numHolders; i++ {
		hAcc = hAcc*33 + checkTree(holders[i].tree) + uint64(len(holders[i].label)) + holders[i].rev
	}
	return acc ^ hAcc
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
	maxDepth := argInt(3, 14)
	barrierRounds := argInt(4, 120)
	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce(maxDepth, barrierRounds)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		last = runOnce(maxDepth, barrierRounds)
		ms := float64(time.Since(t0).Nanoseconds()) / 1e6
		fmt.Printf("RUN_MS=%.6f\n", ms)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
