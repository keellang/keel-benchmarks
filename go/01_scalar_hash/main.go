package main

import (
	"encoding/binary"
	"fmt"
	"os"
	"strconv"
	"time"
)

var iv = [8]uint64{
	0x6a09e667f3bcc908, 0xbb67ae8584caa73b,
	0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1,
	0x510e527fade682d1, 0x9b05688c2b3e6c1f,
	0x1f83d9abfb41bd6b, 0x5be0cd19137e2179,
}

var sigma = [10][16]uint8{
	{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15},
	{14, 10, 4, 8, 9, 15, 13, 6, 1, 12, 0, 2, 11, 7, 5, 3},
	{11, 8, 12, 0, 5, 2, 15, 13, 10, 14, 3, 6, 7, 1, 9, 4},
	{7, 9, 3, 1, 13, 12, 11, 14, 2, 6, 5, 10, 4, 0, 15, 8},
	{9, 0, 5, 7, 2, 4, 10, 15, 14, 1, 11, 12, 6, 8, 3, 13},
	{2, 12, 6, 10, 0, 11, 8, 3, 4, 13, 7, 5, 15, 14, 1, 9},
	{12, 5, 1, 15, 14, 13, 4, 10, 0, 7, 6, 3, 9, 2, 8, 11},
	{13, 11, 7, 14, 12, 1, 3, 9, 5, 0, 15, 4, 8, 6, 2, 10},
	{6, 15, 14, 9, 11, 3, 0, 8, 12, 2, 13, 7, 1, 4, 10, 5},
	{10, 2, 8, 4, 7, 6, 1, 5, 15, 11, 9, 14, 3, 12, 13, 0},
}

func rotr64(x uint64, n uint) uint64 { return (x >> n) | (x << (64 - n)) }

func blake2bXorFirst(data []byte, salt uint64) uint64 {
	h := iv
	h[0] ^= 0x01010020
	total := len(data)
	offset := 0
	var m [16]uint64
	var v [16]uint64
	for {
		last := total-offset <= 128
		endPos := offset + 128
		var flag uint64
		if last {
			endPos = total
			flag = ^uint64(0)
		}
		if endPos-offset == 128 {
			blk := data[offset : offset+128]
			for i := 0; i < 16; i++ {
				m[i] = binary.LittleEndian.Uint64(blk[i*8:])
			}
		} else {
			var blk [128]byte
			copy(blk[:], data[offset:endPos])
			for i := 0; i < 16; i++ {
				m[i] = binary.LittleEndian.Uint64(blk[i*8:])
			}
		}
		if offset == 0 {
			m[0] ^= salt & 255
		}
		copy(v[:8], h[:])
		copy(v[8:], iv[:])
		v[12] ^= uint64(endPos)
		v[14] ^= flag

		for r := 0; r < 12; r++ {
			s := &sigma[r%10]
			v[0] = v[0] + v[4] + m[s[0]]; v[12] = rotr64(v[12]^v[0], 32)
			v[8] = v[8] + v[12]; v[4] = rotr64(v[4]^v[8], 24)
			v[0] = v[0] + v[4] + m[s[1]]; v[12] = rotr64(v[12]^v[0], 16)
			v[8] = v[8] + v[12]; v[4] = rotr64(v[4]^v[8], 63)

			v[1] = v[1] + v[5] + m[s[2]]; v[13] = rotr64(v[13]^v[1], 32)
			v[9] = v[9] + v[13]; v[5] = rotr64(v[5]^v[9], 24)
			v[1] = v[1] + v[5] + m[s[3]]; v[13] = rotr64(v[13]^v[1], 16)
			v[9] = v[9] + v[13]; v[5] = rotr64(v[5]^v[9], 63)

			v[2] = v[2] + v[6] + m[s[4]]; v[14] = rotr64(v[14]^v[2], 32)
			v[10] = v[10] + v[14]; v[6] = rotr64(v[6]^v[10], 24)
			v[2] = v[2] + v[6] + m[s[5]]; v[14] = rotr64(v[14]^v[2], 16)
			v[10] = v[10] + v[14]; v[6] = rotr64(v[6]^v[10], 63)

			v[3] = v[3] + v[7] + m[s[6]]; v[15] = rotr64(v[15]^v[3], 32)
			v[11] = v[11] + v[15]; v[7] = rotr64(v[7]^v[11], 24)
			v[3] = v[3] + v[7] + m[s[7]]; v[15] = rotr64(v[15]^v[3], 16)
			v[11] = v[11] + v[15]; v[7] = rotr64(v[7]^v[11], 63)

			v[0] = v[0] + v[5] + m[s[8]]; v[15] = rotr64(v[15]^v[0], 32)
			v[10] = v[10] + v[15]; v[5] = rotr64(v[5]^v[10], 24)
			v[0] = v[0] + v[5] + m[s[9]]; v[15] = rotr64(v[15]^v[0], 16)
			v[10] = v[10] + v[15]; v[5] = rotr64(v[5]^v[10], 63)

			v[1] = v[1] + v[6] + m[s[10]]; v[12] = rotr64(v[12]^v[1], 32)
			v[11] = v[11] + v[12]; v[6] = rotr64(v[6]^v[11], 24)
			v[1] = v[1] + v[6] + m[s[11]]; v[12] = rotr64(v[12]^v[1], 16)
			v[11] = v[11] + v[12]; v[6] = rotr64(v[6]^v[11], 63)

			v[2] = v[2] + v[7] + m[s[12]]; v[13] = rotr64(v[13]^v[2], 32)
			v[8] = v[8] + v[13]; v[7] = rotr64(v[7]^v[8], 24)
			v[2] = v[2] + v[7] + m[s[13]]; v[13] = rotr64(v[13]^v[2], 16)
			v[8] = v[8] + v[13]; v[7] = rotr64(v[7]^v[8], 63)

			v[3] = v[3] + v[4] + m[s[14]]; v[14] = rotr64(v[14]^v[3], 32)
			v[9] = v[9] + v[14]; v[4] = rotr64(v[4]^v[9], 24)
			v[3] = v[3] + v[4] + m[s[15]]; v[14] = rotr64(v[14]^v[3], 16)
			v[9] = v[9] + v[14]; v[4] = rotr64(v[4]^v[9], 63)
		}
		for i := 0; i < 8; i++ {
			h[i] ^= v[i] ^ v[i+8]
		}
		if last {
			break
		}
		offset += 128
	}
	return h[0] ^ h[1] ^ h[2] ^ h[3]
}

func makeBuffer(size int) []byte {
	buf := make([]byte, size)
	var state uint64 = 0x123456789abcdef0
	for i := 0; i < size; i += 8 {
		state += 0x9e3779b97f4a7c15
		z := state
		z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
		z = (z ^ (z >> 27)) * 0x94d049bb133111eb
		z ^= z >> 31
		binary.LittleEndian.PutUint64(buf[i:], z)
	}
	return buf
}

func scalarKernel(rounds int) uint64 {
	var acc uint64 = 0x8000000000000000
	f := 0.0
	f = -f
	for i := 0; i < rounds; i++ {
		sh := uint(i & 63)
		acc = acc*6364136223846793005 + 1442695040888963407
		acc = acc ^ (acc >> sh) ^ (acc << (63 - sh))
		x := float64((i&1023)-512) * 0.0009765625
		f = f*0.5 + (x*x-0.125)*0.25
	}
	var fi uint64 = 3
	if f > 0.0 {
		fi = 1
	} else if f < 0.0 {
		fi = 2
	}
	return acc ^ fi
}

func runOnce(buf []byte, hashReps, scalarReps int) uint64 {
	var acc uint64
	for i := 0; i < hashReps; i++ {
		acc ^= blake2bXorFirst(buf, uint64(i))
	}
	return acc ^ scalarKernel(scalarReps)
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
	hashReps := argInt(3, 4)
	buf := makeBuffer(1048576)
	scalarReps := 1000000
	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce(buf, hashReps, scalarReps)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		last = runOnce(buf, hashReps, scalarReps)
		ms := float64(time.Since(t0).Nanoseconds()) / 1e6
		fmt.Printf("RUN_MS=%.6f\n", ms)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
