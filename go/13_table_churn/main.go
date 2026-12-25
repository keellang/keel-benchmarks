package main

import (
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

type oEntry struct {
	k, v       int64
	prev, next *oEntry
}

type orderedMap struct {
	m          map[int64]*oEntry
	head, tail *oEntry
}

func newOrderedMap() *orderedMap { return &orderedMap{m: make(map[int64]*oEntry)} }

func (om *orderedMap) insert(k, v int64) {
	if e, ok := om.m[k]; ok {
		e.v = v
		return
	}
	e := &oEntry{k: k, v: v, prev: om.tail}
	if om.tail != nil {
		om.tail.next = e
	} else {
		om.head = e
	}
	om.tail = e
	om.m[k] = e
}

func (om *orderedMap) remove(k int64) (int64, bool) {
	e, ok := om.m[k]
	if !ok {
		return 0, false
	}
	delete(om.m, k)
	if e.prev != nil {
		e.prev.next = e.next
	} else {
		om.head = e.next
	}
	if e.next != nil {
		e.next.prev = e.prev
	} else {
		om.tail = e.prev
	}
	return e.v, true
}

func (om *orderedMap) get(k int64) (int64, bool) {
	e, ok := om.m[k]
	if !ok {
		return 0, false
	}
	return e.v, true
}

func (om *orderedMap) clone() *orderedMap {
	dst := newOrderedMap()
	for e := om.head; e != nil; e = e.next {
		dst.insert(e.k, e.v)
	}
	return dst
}

func churnPhase(n, ops int64) uint64 {
	m := newOrderedMap()
	for i := int64(0); i < n; i++ {
		m.insert(i, int64(sm64(uint64(i))))
	}
	h := fnvOffset
	nextKey := n
	for step := int64(0); step < ops; step++ {
		rmKey := int64((sm64(uint64(step)) & 0x7FFFFFFF) % uint64(nextKey))
		if old, ok := m.remove(rmKey); ok {
			h = fnvMix(h, uint64(old))
		} else {
			h = fnvMix(h, ^uint64(0))
		}
		m.insert(nextKey, int64(sm64(uint64(nextKey^step))))
		nextKey++
	}
	h = fnvMix(h, uint64(len(m.m)))
	for e := m.head; e != nil; e = e.next {
		h = fnvMix(fnvMix(h, uint64(e.k)), uint64(e.v))
	}
	return h
}

func lookupMissPhase(n, queries int64) uint64 {
	m := make(map[string]int64, n)
	for i := int64(0); i < n; i++ {
		m["key_"+strconv.FormatInt(i, 10)] = i * 17
	}
	h := fnvOffset
	for q := int64(0); q < queries; q++ {
		var k string
		if (q & 1) == 0 {
			k = "key_" + strconv.FormatInt(int64((sm64(uint64(q))&0x7FFFFFFF)%uint64(n)), 10)
		} else {
			k = "miss_" + strconv.FormatInt(q, 10)
		}
		if v, ok := m[k]; ok {
			h = fnvMix(h, uint64(v))
		} else {
			h = fnvMix(h, 0x55)
		}
	}
	return h
}

func snapshotCowPhase(n, mutCount int64) uint64 {
	m := newOrderedMap()
	for i := int64(0); i < n; i++ {
		m.insert(i, i*31)
	}
	h := fnvOffset
	for k := int64(0); k < mutCount; k++ {
		snap := m.clone()
		target := (k * 37) % n
		m.insert(target, k*131)
		if v, ok := snap.get(target); ok {
			h = fnvMix(h, uint64(v))
		} else {
			h = fnvMix(h, ^uint64(6))
		}
	}
	if v, ok := m.get(0); ok {
		return fnvMix(h, uint64(v))
	}
	return h
}

type tupKey struct {
	a int64
	s string
}
type nomKey struct{ hi, lo int64 }

func nominalAndTuplePhase(n int64) uint64 {
	tm := make(map[tupKey]int64, n)
	nm := make(map[nomKey]int64, n)
	for i := int64(0); i < n; i++ {
		tm[tupKey{i & 63, "t_" + strconv.FormatInt(i, 10)}] = i
		nm[nomKey{i / 64, i % 64}] = i * 7
	}
	h := fnvOffset
	for j := int64(0); j < n; j++ {
		if v, ok := tm[tupKey{j & 63, "t_" + strconv.FormatInt(j, 10)}]; ok {
			h = fnvMix(h, uint64(v))
		}
		if v, ok := nm[nomKey{j / 64, j % 64}]; ok {
			h = fnvMix(h, uint64(v))
		}
	}
	return h
}

func atoi64Def(args []string, idx int, def int64) int64 {
	if len(args) > idx {
		if v, err := strconv.ParseInt(args[idx], 10, 64); err == nil {
			return v
		}
	}
	return def
}

func main() {
	args := os.Args[1:]
	warmup := int(atoi64Def(args, 0, 0))
	runs := int(atoi64Def(args, 1, 3))
	n := atoi64Def(args, 2, 1024)
	ops := atoi64Def(args, 3, 2048)
	cowIters := atoi64Def(args, 4, 8)
	ntN := n
	if ntN > 1024 {
		ntN = 1024
	}

	var last uint64
	for w := 0; w < warmup; w++ {
		h1 := churnPhase(n, ops)
		h2 := lookupMissPhase(n, ops)
		h3 := snapshotCowPhase(n, cowIters)
		h4 := nominalAndTuplePhase(ntN)
		last = fnvMix(fnvMix(fnvMix(h1, h2), h3), h4)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		h1 := churnPhase(n, ops)
		t1 := time.Now()
		h2 := lookupMissPhase(n, ops)
		t2 := time.Now()
		h3 := snapshotCowPhase(n, cowIters)
		t3 := time.Now()
		h4 := nominalAndTuplePhase(ntN)
		t4 := time.Now()
		last = fnvMix(fnvMix(fnvMix(h1, h2), h3), h4)
		fmt.Printf("PHASE_MS=churn=%.6f\n", float64(t1.Sub(t0).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=lookup_miss=%.6f\n", float64(t2.Sub(t1).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=snapshot_cow=%.6f\n", float64(t3.Sub(t2).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=nom_tuple=%.6f\n", float64(t4.Sub(t3).Nanoseconds())/1e6)
		fmt.Printf("RUN_MS=%.6f\n", float64(t4.Sub(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
