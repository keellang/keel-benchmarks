package main

import (
	"fmt"
	"os"
	"strconv"
	"time"
	"unicode/utf8"
)

type jKind int

const (
	jNull jKind = iota
	jBool
	jInt
	jStr
	jArr
	jObj
)

type jEntry struct {
	k string
	v *Json
}

type Json struct {
	kind    jKind
	b       bool
	i       int64
	s       string
	arr     []*Json
	entries []jEntry
}

type parser struct {
	src []byte
	pos int
}

func (p *parser) skipWS() {
	for p.pos < len(p.src) {
		c := p.src[p.pos]
		if c == ' ' || c == '\t' || c == '\n' || c == '\r' {
			p.pos++
		} else {
			break
		}
	}
}

func (p *parser) parseStr() string {
	p.pos++
	var out []byte
	for p.pos < len(p.src) {
		c := p.src[p.pos]
		if c == '"' {
			p.pos++
			break
		}
		if c == '\\' {
			p.pos++
			e := p.src[p.pos]
			p.pos++
			switch e {
			case 'n':
				out = append(out, '\n')
			case 't':
				out = append(out, '\t')
			case 'r':
				out = append(out, '\r')
			default:
				out = append(out, e)
			}
		} else {
			out = append(out, c)
			p.pos++
		}
	}
	if !utf8.Valid(out) {
		panic("utf8")
	}
	return string(out)
}

func (p *parser) parseInt() int64 {
	neg := false
	if p.pos < len(p.src) && p.src[p.pos] == '-' {
		neg = true
		p.pos++
	}
	var n uint64
	for p.pos < len(p.src) {
		c := p.src[p.pos]
		if c >= '0' && c <= '9' {
			n = n*10 + uint64(c-'0')
			p.pos++
		} else {
			break
		}
	}
	if neg {
		return int64(-n)
	}
	return int64(n)
}

func (p *parser) parseValue() *Json {
	p.skipWS()
	switch p.src[p.pos] {
	case '"':
		return &Json{kind: jStr, s: p.parseStr()}
	case '[':
		p.pos++
		p.skipWS()
		if p.pos < len(p.src) && p.src[p.pos] == ']' {
			p.pos++
			return &Json{kind: jArr}
		}
		var items []*Json
		for {
			items = append(items, p.parseValue())
			p.skipWS()
			if p.src[p.pos] == ',' {
				p.pos++
			} else {
				p.pos++
				break
			}
		}
		return &Json{kind: jArr, arr: items}
	case '{':
		p.pos++
		p.skipWS()
		if p.pos < len(p.src) && p.src[p.pos] == '}' {
			p.pos++
			return &Json{kind: jObj}
		}
		var entries []jEntry
		for {
			p.skipWS()
			k := p.parseStr()
			p.skipWS()
			p.pos++ // ':'
			v := p.parseValue()
			found := false
			for idx := range entries {
				if entries[idx].k == k {
					entries[idx].v = v
					found = true
					break
				}
			}
			if !found {
				entries = append(entries, jEntry{k: k, v: v})
			}
			p.skipWS()
			if p.src[p.pos] == ',' {
				p.pos++
			} else {
				p.pos++
				break
			}
		}
		return &Json{kind: jObj, entries: entries}
	case 't':
		p.pos += 4
		return &Json{kind: jBool, b: true}
	case 'f':
		p.pos += 5
		return &Json{kind: jBool, b: false}
	case 'n':
		p.pos += 4
		return &Json{kind: jNull}
	default:
		return &Json{kind: jInt, i: p.parseInt()}
	}
}

func transform(j *Json, depth int64) *Json {
	switch j.kind {
	case jNull:
		return &Json{kind: jNull}
	case jBool:
		return &Json{kind: jBool, b: !j.b}
	case jInt:
		return &Json{kind: jInt, i: int64(uint64(j.i)*3 + uint64(depth))}
	case jStr:
		return &Json{kind: jStr, s: j.s}
	case jArr:
		out := make([]*Json, len(j.arr))
		for i, v := range j.arr {
			out[i] = transform(v, depth+1)
		}
		return &Json{kind: jArr, arr: out}
	case jObj:
		out := make([]jEntry, len(j.entries))
		for i, e := range j.entries {
			out[i] = jEntry{k: e.k, v: transform(e.v, depth+1)}
		}
		return &Json{kind: jObj, entries: out}
	}
	return j
}

func writeEscaped(out []byte, s string) []byte {
	out = append(out, '"')
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch c {
		case '"':
			out = append(out, '\\', '"')
		case '\\':
			out = append(out, '\\', '\\')
		case '\n':
			out = append(out, '\\', 'n')
		default:
			out = append(out, c)
		}
	}
	return append(out, '"')
}

func writeJson(out []byte, j *Json) []byte {
	switch j.kind {
	case jNull:
		return append(out, "null"...)
	case jBool:
		if j.b {
			return append(out, "true"...)
		}
		return append(out, "false"...)
	case jInt:
		return strconv.AppendInt(out, j.i, 10)
	case jStr:
		return writeEscaped(out, j.s)
	case jArr:
		out = append(out, '[')
		for i, v := range j.arr {
			if i > 0 {
				out = append(out, ',')
			}
			out = writeJson(out, v)
		}
		return append(out, ']')
	case jObj:
		out = append(out, '{')
		for i, e := range j.entries {
			if i > 0 {
				out = append(out, ',')
			}
			out = writeEscaped(out, e.k)
			out = append(out, ':')
			out = writeJson(out, e.v)
		}
		return append(out, '}')
	}
	return out
}

func countRunesAndTags(j *Json, tags map[string]struct{}) uint64 {
	switch j.kind {
	case jNull:
		return 1
	case jBool:
		if j.b {
			return 2
		}
		return 3
	case jInt:
		return uint64(j.i & 255)
	case jStr:
		tags[j.s] = struct{}{}
		return uint64(utf8.RuneCountInString(j.s))
	case jArr:
		var sum uint64
		for _, v := range j.arr {
			sum += countRunesAndTags(v, tags)
		}
		return sum
	case jObj:
		var sum uint64
		for _, e := range j.entries {
			sum += uint64(utf8.RuneCountInString(e.k))
			sum += countRunesAndTags(e.v, tags)
		}
		return sum
	}
	return 0
}

func fnv1a(b []byte) uint64 {
	var h uint64 = 0xcbf29ce484222325
	for _, c := range b {
		h = (h ^ uint64(c)) * 1099511628211
	}
	return h
}

type bounce struct {
	done bool
	val  uint64
	more func() bounce
}

func mutualA(n, acc uint64) bounce {
	if n == 0 {
		return bounce{done: true, val: acc}
	}
	return bounce{more: func() bounce { return mutualB(n-1, acc+n*7) }}
}
func mutualB(n, acc uint64) bounce {
	if n == 0 {
		return bounce{done: true, val: acc}
	}
	return bounce{more: func() bounce { return mutualA(n-1, acc^(n*13)) }}
}
func trampoline(b bounce) uint64 {
	for !b.done {
		b = b.more()
	}
	return b.val
}

func buildFixture(nItems int) []byte {
	out := make([]byte, 0, nItems*140)
	out = append(out, `{"records":[`...)
	for i := 0; i < nItems; i++ {
		if i > 0 {
			out = append(out, ',')
		}
		var tag string
		switch i % 4 {
		case 0:
			tag = fmt.Sprintf("alpha_雪_%d", i%16)
		case 1:
			tag = fmt.Sprintf("beta_🚀_%d", i%16)
		case 2:
			tag = fmt.Sprintf("gamma_αβ_%d", i%16)
		default:
			tag = fmt.Sprintf(`delta\nquote\"_%d`, i%16)
		}
		flag := "false"
		if i%2 == 0 {
			flag = "true"
		}
		rec := fmt.Sprintf(`{"id":%d,"name":"%s","active":%s,"meta":{"score":%d,"nil":null,"nums":[%d,%d,%d]}}`,
			i, tag, flag, i*17-500, i, i+1, i*2)
		out = append(out, rec...)
	}
	out = append(out, "]}"...)
	return out
}

func runOnce(src []byte, reps int, trampSteps uint64) uint64 {
	var acc uint64
	ser := make([]byte, 0, len(src))
	for i := 0; i < reps; i++ {
		p := parser{src: src, pos: 0}
		ast := p.parseValue()
		ast2 := transform(ast, 1)
		tags := make(map[string]struct{}, 64)
		rcount := countRunesAndTags(ast2, tags)
		ser = writeJson(ser[:0], ast2)
		h := fnv1a(ser)
		acc = acc*31 + h + rcount + uint64(len(tags))
	}
	return acc ^ trampoline(mutualA(trampSteps, 17))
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
	reps := argInt(3, 10)
	src := buildFixture(250)
	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce(src, reps, 10000)
	}
	for r := 0; r < runs; r++ {
		t0 := time.Now()
		last = runOnce(src, reps, 10000)
		ms := float64(time.Since(t0).Nanoseconds()) / 1e6
		fmt.Printf("RUN_MS=%.6f\n", ms)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
