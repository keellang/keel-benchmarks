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

func kForward(a, b []int64, n int) uint64 {
	var acc uint64
	for i := 0; i < n; i++ {
		acc += uint64(a[i] + b[i])
	}
	return acc
}
func kReverse(a, b []int64, n int) uint64 {
	var acc uint64
	for i := n - 1; i >= 0; i-- {
		acc += uint64(a[i] + b[i])
	}
	return acc
}
func kStride2(a, b []int64, n int) uint64 {
	var acc uint64
	for i := 0; i < n; i += 2 {
		acc += uint64(a[i] + b[i])
	}
	return acc
}
func kOffset(a, b []int64, n int) uint64 {
	var acc uint64
	for i := 0; i < n-1; i++ {
		acc += uint64(a[i+1] - b[i])
	}
	return acc
}
func kConditional(a, b []int64, n int) uint64 {
	var acc uint64
	for i := 0; i < n; i++ {
		if a[i] > b[i] {
			acc += uint64(a[i] - b[i])
		} else {
			acc += uint64(b[i] - a[i])
		}
	}
	return acc
}
func kFlat2D(a []int64, rows, cols int) uint64 {
	var acc uint64
	for r := 0; r < rows; r++ {
		base := r * cols
		for c := 0; c < cols; c++ {
			acc += uint64(a[base+c]) * uint64(r+1)
		}
	}
	return acc
}
func kSimdStream(buf []byte) uint64 {
	var acc uint64
	for off := 0; off+16 <= len(buf); off += 16 {
		for k := 0; k < 16; k++ {
			x := int(buf[off+k]) + 3
			if x > 255 {
				x = 255
			}
			acc += uint64(x)
		}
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
	n := atoiDef(args, 2, 65536)
	reps := atoiDef(args, 3, 8)
	cols := 64
	rows := n / cols
	a := make([]int64, n)
	b := make([]int64, n)
	sb := make([]byte, n)
	for i := 0; i < n; i++ {
		a[i] = int64(sm64(101+uint64(i)) & 0xFFFF)
		b[i] = int64(sm64(202+uint64(i)) & 0xFFFF)
		sb[i] = byte(sm64(uint64(i)) & 255)
	}
	var last uint64
	for w := 0; w < warmup; w++ {
		var s1, s2, s3, s4, s5, s6, s7 uint64
		for k := 0; k < reps; k++ {
			s1 += kForward(a, b, n)
			s2 += kReverse(a, b, n)
			s3 += kStride2(a, b, n)
			s4 += kOffset(a, b, n)
			s5 += kConditional(a, b, n)
			s6 += kFlat2D(a, rows, cols)
			s7 += kSimdStream(sb)
		}
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvOffset, s1), s2), s3), s4), s5), s6), s7)
	}
	for r := 0; r < runs; r++ {
		var s1, s2, s3, s4, s5, s6, s7 uint64
		t0 := time.Now()
		for k := 0; k < reps; k++ {
			s1 += kForward(a, b, n)
		}
		t1 := time.Now()
		for k := 0; k < reps; k++ {
			s2 += kReverse(a, b, n)
		}
		t2 := time.Now()
		for k := 0; k < reps; k++ {
			s3 += kStride2(a, b, n)
		}
		t3 := time.Now()
		for k := 0; k < reps; k++ {
			s4 += kOffset(a, b, n)
		}
		t4 := time.Now()
		for k := 0; k < reps; k++ {
			s5 += kConditional(a, b, n)
		}
		t5 := time.Now()
		for k := 0; k < reps; k++ {
			s6 += kFlat2D(a, rows, cols)
		}
		t6 := time.Now()
		for k := 0; k < reps; k++ {
			s7 += kSimdStream(sb)
		}
		t7 := time.Now()
		last = fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvMix(fnvOffset, s1), s2), s3), s4), s5), s6), s7)
		fmt.Printf("PHASE_MS=forward=%.6f\n", float64(t1.Sub(t0).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=reverse=%.6f\n", float64(t2.Sub(t1).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=stride2=%.6f\n", float64(t3.Sub(t2).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=offset=%.6f\n", float64(t4.Sub(t3).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=conditional=%.6f\n", float64(t5.Sub(t4).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=flat2d=%.6f\n", float64(t6.Sub(t5).Nanoseconds())/1e6)
		fmt.Printf("PHASE_MS=simd_stream=%.6f\n", float64(t7.Sub(t6).Nanoseconds())/1e6)
		fmt.Printf("RUN_MS=%.6f\n", float64(t7.Sub(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
