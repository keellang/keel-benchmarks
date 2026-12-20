package main

import (
	"fmt"
	"os"
	"strconv"
	"time"
)

func fannkuch(n int) uint64 {
	var p, q, s [32]int
	for i := 0; i < n; i++ {
		p[i], q[i], s[i] = i, i, i
	}
	sign, maxFlips, sum := 1, 0, 0
	for {
		q0 := p[0]
		if q0 != 0 {
			for k := 1; k < n; k++ {
				q[k] = p[k]
			}
			flips := 1
			for {
				qq := q[q0]
				if qq == 0 {
					sum += sign * flips
					if flips > maxFlips {
						maxFlips = flips
					}
					break
				}
				q[q0] = q0
				if q0 >= 3 {
					for lo, hi := 1, q0-1; lo < hi; lo, hi = lo+1, hi-1 {
						q[lo], q[hi] = q[hi], q[lo]
					}
				}
				q0 = qq
				flips++
			}
		}
		if sign == 1 {
			p[0], p[1] = p[1], p[0]
			sign = -1
		} else {
			p[1], p[2] = p[2], p[1]
			sign = 1
			for idx := 2; idx < n; idx++ {
				sx := s[idx]
				if sx != 0 {
					s[idx] = sx - 1
					break
				}
				if idx == n-1 {
					return uint64(uint32(sum)) | (uint64(uint32(maxFlips)) << 32)
				}
				s[idx] = idx
				t0 := p[0]
				for m := 0; m <= idx; m++ {
					p[m] = p[m+1]
				}
				p[idx+1] = t0
			}
		}
	}
}

func atoi(idx, def int) int {
	if len(os.Args) > idx {
		if v, err := strconv.Atoi(os.Args[idx]); err == nil {
			return v
		}
	}
	return def
}

func main() {
	warmup := atoi(1, 1)
	reps := atoi(2, 5)
	n := atoi(3, 9)
	var last uint64
	for w := 0; w < warmup; w++ {
		last = fannkuch(n)
	}
	for r := 0; r < reps; r++ {
		t0 := time.Now()
		last = fannkuch(n)
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
