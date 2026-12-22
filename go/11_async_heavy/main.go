package main

import (
	"encoding/binary"
	"fmt"
	"io"
	"net"
	"os"
	"runtime"
	"strconv"
	"sync"
	"time"
)

func splitmix64(x uint64) uint64 {
	z := x + 0x9e3779b97f4a7c15
	z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9
	z = (z ^ (z >> 27)) * 0x94d049bb133111eb
	return z ^ (z >> 31)
}

func argInt(i, def int) int {
	if len(os.Args) > i {
		if v, err := strconv.Atoi(os.Args[i]); err == nil {
			return v
		}
	}
	return def
}

func runOnce(numTasks int) uint64 {
	sockTasks := numTasks / 4
	if sockTasks < 1 {
		sockTasks = 1
	}
	timerTasks := numTasks - sockTasks

	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	port := ln.Addr().(*net.TCPAddr).Port

	var srvWg sync.WaitGroup
	srvWg.Add(1)
	go func() {
		defer srvWg.Done()
		for i := 0; i < sockTasks; i++ {
			conn, err := ln.Accept()
			if err != nil {
				panic(err)
			}
			srvWg.Add(1)
			go func(c net.Conn) {
				defer srvWg.Done()
				defer c.Close()
				if tc, ok := c.(*net.TCPConn); ok {
					_ = tc.SetNoDelay(true)
				}
				var buf [32]byte
				for r := 0; r < 4; r++ {
					if _, err := io.ReadFull(c, buf[:]); err != nil {
						panic(err)
					}
					for w := 0; w < 4; w++ {
						v := binary.LittleEndian.Uint64(buf[w*8:]) ^ 0xa5a5a5a5a5a5a5a5
						binary.LittleEndian.PutUint64(buf[w*8:], v)
					}
					if _, err := c.Write(buf[:]); err != nil {
						panic(err)
					}
				}
			}(conn)
		}
	}()

	results := make([]uint64, sockTasks)
	var cliWg sync.WaitGroup
	for cid := 0; cid < sockTasks; cid++ {
		cliWg.Add(1)
		go func(id int) {
			defer cliWg.Done()
			conn, err := net.Dial("tcp4", fmt.Sprintf("127.0.0.1:%d", port))
			if err != nil {
				panic(err)
			}
			defer conn.Close()
			if tc, ok := conn.(*net.TCPConn); ok {
				_ = tc.SetNoDelay(true)
			}
			var buf [32]byte
			var acc uint64
			for r := 0; r < 4; r++ {
				for w := 0; w < 4; w++ {
					v := splitmix64((uint64(id) << 12) ^ (uint64(r) << 4) ^ uint64(w) ^ 0x77)
					binary.LittleEndian.PutUint64(buf[w*8:], v)
				}
				if _, err := conn.Write(buf[:]); err != nil {
					panic(err)
				}
				if _, err := io.ReadFull(conn, buf[:]); err != nil {
					panic(err)
				}
				for w := 0; w < 4; w++ {
					acc ^= binary.LittleEndian.Uint64(buf[w*8:])
				}
			}
			results[id] = acc
		}(cid)
	}

	ch := make(chan uint64, timerTasks)
	for tid := 0; tid < timerTasks; tid++ {
		go func(id int) {
			if id%16 == 0 {
				time.Sleep(time.Millisecond)
			} else {
				runtime.Gosched()
			}
			ch <- splitmix64(uint64(id)*131 + 0x55)
		}(tid)
	}

	var timerXor uint64
	for i := 0; i < timerTasks; i++ {
		timerXor ^= <-ch
	}

	cliWg.Wait()
	_ = ln.Close()
	srvWg.Wait()

	var sockXor uint64
	for _, v := range results {
		sockXor ^= v
	}
	return sockXor ^ timerXor ^ splitmix64(uint64(numTasks)*7919+17)
}

func main() {
	warmup := argInt(1, 1)
	runs := argInt(2, 3)
	numTasks := argInt(3, 64)

	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce(numTasks)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		last = runOnce(numTasks)
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
