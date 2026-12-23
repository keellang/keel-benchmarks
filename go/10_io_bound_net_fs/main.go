package main

import (
	"fmt"
	"net"
	"os"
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
func arg(i, d int) int {
	if len(os.Args) > i {
		v, e := strconv.Atoi(os.Args[i])
		if e == nil {
			return v
		}
	}
	return d
}
func le(b []byte) uint64 {
	var v uint64
	for i := 0; i < 8; i++ {
		v |= uint64(b[i]) << uint(8*i)
	}
	return v
}
func put(b []byte, v uint64) {
	for i := 0; i < 8; i++ {
		b[i] = byte(v >> uint(8*i))
	}
}
func ioRead(c net.Conn, b []byte) {
	for len(b) > 0 {
		n, err := c.Read(b)
		if n == 0 || err != nil {
			panic("ioRead")
		}
		b = b[n:]
	}
}
func ioWrite(c net.Conn, b []byte) {
	for len(b) > 0 {
		n, _ := c.Write(b)
		b = b[n:]
	}
}
func once(c, q, f int) uint64 {
	ln, _ := net.Listen("tcp4", "127.0.0.1:0")
	port := ln.Addr().(*net.TCPAddr).Port
	var sx uint64
	var aw sync.WaitGroup
	aw.Add(1)
	go func() {
		defer aw.Done()
		for i := 0; i < c; i++ {
			co, _ := ln.Accept()
			aw.Add(1)
			go func(cc net.Conn) {
				defer aw.Done()
				defer cc.Close()
				b := make([]byte, 128)
				for r := 0; r < q; r++ {
					ioRead(cc, b)
					for w := 0; w < 16; w++ {
						put(b[w*8:], le(b[w*8:])^0x5a5a5a5a5a5a5a5a)
					}
					ioWrite(cc, b)
				}
			}(co)
		}
	}()
	var cw sync.WaitGroup
	xs := make([]uint64, c)
	for i := 0; i < c; i++ {
		cw.Add(1)
		go func(cid int) {
			defer cw.Done()
			co, _ := net.Dial("tcp4", fmt.Sprintf("127.0.0.1:%d", port))
			defer co.Close()
			b := make([]byte, 128)
			for r := 0; r < q; r++ {
				for w := 0; w < 16; w++ {
					put(b[w*8:], sm(uint64(cid<<20)^uint64(r<<4)^uint64(w)))
				}
				ioWrite(co, b)
				ioRead(co, b)
				for w := 0; w < 16; w++ {
					xs[cid] ^= le(b[w*8:])
				}
			}
		}(i)
	}
	cw.Wait()
	ln.Close()
	aw.Wait()
	for _, v := range xs {
		sx ^= v
	}
	dir := fmt.Sprintf("keel_bench10_%d", os.Getpid())
	os.Mkdir(dir, 0755)
	var fx uint64
	files := make([]string, f)
	for i := 0; i < f; i++ {
		p := fmt.Sprintf("%s/f_%d.bin", dir, i)
		files[i] = p
		b := make([]byte, 4096)
		for w := 0; w < 512; w++ {
			put(b[w*8:], sm(uint64(i<<16)^uint64(w)^0x1234))
		}
		if err := os.WriteFile(p, b, 0644); err != nil {
			panic(err)
		}
	}
	for _, p := range files {
		rb, err := os.ReadFile(p)
		if err != nil {
			panic(err)
		}
		for w := 0; w < 512; w++ {
			fx ^= sm(le(rb[w*8:]))
		}
		if err := os.Remove(p); err != nil {
			panic(err)
		}
	}
	os.Remove(dir)
	return sx ^ fx ^ sm(uint64(c)*1000003+uint64(q)*1009+uint64(f))
}
func main() {
	w, r, c, q, f := arg(1, 1), arg(2, 3), arg(3, 4), arg(4, 16), arg(5, 16)
	var last uint64
	for i := 0; i < w; i++ {
		last = once(c, q, f)
	}
	for i := 0; i < r; i++ {
		t := time.Now()
		last = once(c, q, f)
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
