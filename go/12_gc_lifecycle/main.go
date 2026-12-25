package main

import (
	"encoding/binary"
	"fmt"
	"os"
	"strconv"
	"time"
)

const (
	fnvOffset uint64 = 0xcbf29ce484222325
	fnvPrime  uint64 = 1099511628211
)

func fnvMix(h, v uint64) uint64 { return (h ^ v) * fnvPrime }

func sm64(x uint64) uint64 {
	z := x + 0x9e3779b97f4a7c15
	z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
	z = (z ^ (z >> 27)) * 0x94d049bb133111eb
	return z ^ (z >> 31)
}

type graphNode struct {
	tag, a, b int64
	payload   []byte
	next      *graphNode
}

func makeBlob(seed uint64, sizeBytes int) []byte {
	nWords := sizeBytes / 8
	d := make([]byte, nWords*8)
	for i := 0; i < nWords; i++ {
		binary.LittleEndian.PutUint64(d[i*8:], sm64(seed*131+uint64(i)))
	}
	return d
}

func makeChain(seed uint64, depth int, blobBytes int) *graphNode {
	cur := &graphNode{tag: int64(seed & 0xFFFF), a: int64(seed), b: int64(seed * 3), payload: makeBlob(seed, blobBytes)}
	for d := 1; d < depth; d++ {
		s := seed + uint64(d)*17
		cur = &graphNode{tag: int64(s & 0xFFFF), a: int64(s), b: int64(d), payload: makeBlob(s, 64), next: cur}
	}
	return cur
}

func hashNode(n *graphNode) uint64 {
	h := fnvOffset
	for cur := n; cur != nil; cur = cur.next {
		h = fnvMix(h, uint64(cur.tag))
		h = fnvMix(h, uint64(cur.a))
		h = fnvMix(h, uint64(len(cur.payload)))
		if len(cur.payload) > 0 {
			h = fnvMix(h, uint64(cur.payload[0]))
			h = fnvMix(h, uint64(cur.payload[len(cur.payload)-1]))
		}
	}
	return h
}

func survivalPhase(rounds, items, survivePct, blobBytes int) uint64 {
	const ringCap = 256
	empty := &graphNode{}
	ring := make([]*graphNode, ringCap)
	for i := 0; i < ringCap; i++ {
		ring[i] = empty
	}
	var keepCount int64
	h := fnvOffset
	for r := 0; r < rounds; r++ {
		for i := 0; i < items; i++ {
			seed := uint64(r)*100003 + uint64(i)*37 + uint64(survivePct)
			bsz := 128
			if (i & 31) == 0 {
				bsz = blobBytes
			}
			node := makeChain(seed, 4, bsz)
			if ((i*29 + r*13) % 100) < survivePct {
				slot := int(keepCount & (ringCap - 1))
				ring[slot] = node
				keepCount++
			} else {
				h = fnvMix(h, uint64(node.tag)^uint64(len(node.payload)))
			}
		}
		if (r & 3) == 3 {
			for s := 0; s < ringCap; s++ {
				if (s & 1) == 0 {
					ring[s] = empty
				}
			}
		}
	}
	for _, n := range ring {
		h = fnvMix(h, hashNode(n))
	}
	return fnvMix(h, uint64(keepCount))
}

type boxed struct{ val, tag int64 }

var sinkLen int

func remsetPhase(arrLen, mutRounds int) uint64 {
	table := make([]*boxed, arrLen)
	for i := 0; i < arrLen; i++ {
		table[i] = &boxed{val: int64(i), tag: int64(i & 255)}
	}
	for p := 0; p < 12; p++ {
		tmp := makeBlob(uint64(p+999), 4194304/16)
		sinkLen += len(tmp)
	}
	h := fnvOffset
	for r := 0; r < mutRounds; r++ {
		i1 := (r*997 + 17) % arrLen
		i2 := (r*1301 + 53) % arrLen
		table[i1] = &boxed{val: int64(r*3 + 1), tag: int64(i1 & 255)}
		table[i2] = &boxed{val: int64(r*5 + 2), tag: int64(i2 & 255)}
		for k := 0; k < 32; k++ {
			tr := makeChain(uint64(r*1000+k), 2, 16384)
			h = fnvMix(h, uint64(tr.tag))
		}
	}
	for _, item := range table {
		h = fnvMix(h, uint64(item.val^item.tag))
	}
	return h
}

func fatHandlePhase(churnRounds int) uint64 {
	buf := makeBlob(424242, 16384)
	sl := buf[512:4608]
	bias := int64(sl[0]) + 7
	nested := func(x int64) int64 {
		inner := func(y int64) int64 { return y + bias }
		return inner(x * 3)
	}
	var acc int64
	for r := 0; r < churnRounds; r++ {
		tmp := make([]int64, 64)
		for j := 0; j < 64; j++ {
			tmp[j] = nested(int64(r*64 + j))
		}
		acc += int64(len(tmp)) + tmp[0]
	}
	h := fnvMix(fnvOffset, uint64(acc))
	for i := 0; i < len(sl); i += 8 {
		h = fnvMix(h, uint64(sl[i])+uint64(i))
	}
	return h
}

func majorGcWavePhase(waves, waveBlobs, blobBytes int) uint64 {
	h := fnvOffset
	for w := 0; w < waves; w++ {
		keep := make([][]byte, waveBlobs)
		for i := 0; i < waveBlobs; i++ {
			keep[i] = makeBlob(uint64(w)*10007+uint64(i), blobBytes)
		}
		for _, b := range keep {
			if len(b) > 0 {
				h = fnvMix(h, uint64(b[0]^b[len(b)-1])^uint64(len(b)))
			}
		}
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
	warmup := atoiDef(args, 0, 0)
	runs := atoiDef(args, 1, 3)
	rounds := atoiDef(args, 2, 12)
	items := atoiDef(args, 3, 256)
	blobBytes := atoiDef(args, 4, 65536)
	remLen := atoiDef(args, 5, 16384)
	majorWaves := atoiDef(args, 6, 4)
	waveBlobs := atoiDef(args, 7, 128)
	waveBlobBytes := atoiDef(args, 8, 131072)

	var last uint64
	for w := 0; w < warmup; w++ {
		h1 := survivalPhase(rounds, items, 1, blobBytes)
		h2 := survivalPhase(rounds, items, 25, blobBytes)
		h3 := survivalPhase(rounds, items, 75, blobBytes)
		h4 := remsetPhase(remLen, 40)
		h5 := fatHandlePhase(200)
		h6 := majorGcWavePhase(majorWaves, waveBlobs, waveBlobBytes)
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(h1, h2), h3), h4), h5), h6)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		h1 := survivalPhase(rounds, items, 1, blobBytes)
		h2 := survivalPhase(rounds, items, 25, blobBytes)
		h3 := survivalPhase(rounds, items, 75, blobBytes)
		t1 := time.Now()
		h4 := remsetPhase(remLen, 40)
		t2 := time.Now()
		h5 := fatHandlePhase(200)
		t3 := time.Now()
		h6 := majorGcWavePhase(majorWaves, waveBlobs, waveBlobBytes)
		t4 := time.Now()
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(h1, h2), h3), h4), h5), h6)
		fmt.Printf("PHASE_MS=survival=%.6f\n", float64(t1.Sub(t0).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=remset=%.6f\n", float64(t2.Sub(t1).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=fat_handle=%.6f\n", float64(t3.Sub(t2).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=major_waves=%.6f\n", float64(t4.Sub(t3).Nanoseconds())/1e6)
		fmt.Printf("RUN_MS=%.6f\n", float64(t4.Sub(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
