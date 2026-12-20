package main

import (
	"fmt"
	"math"
	"os"
	"strconv"
	"time"
)

var (
	solarMass   = 39.47841760435743
	daysPerYear = 365.24
)

type body struct {
	x, y, z, vx, vy, vz, mass float64
}

func sqrtNR(x float64) float64 {
	g := 1.0
	if x > 1.0 {
		g = x * 0.5
	}
	for i := 0; i < 12; i++ {
		g = 0.5 * (g + x/g)
	}
	return g
}

func makeBodies() [5]body {
	b := [5]body{
		{0, 0, 0, 0, 0, 0, solarMass},
		{
			4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
			1.66007664274403694e-03 * daysPerYear, 7.69901118419740425e-03 * daysPerYear, -6.90460016972063023e-05 * daysPerYear,
			9.54791938424326609e-04 * solarMass,
		},
		{
			8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
			-2.76742510726862411e-03 * daysPerYear, 4.99852801234917238e-03 * daysPerYear, 2.30417297573763929e-05 * daysPerYear,
			2.85885980666130812e-04 * solarMass,
		},
		{
			1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
			2.96460137564761618e-03 * daysPerYear, 2.37847173959480950e-03 * daysPerYear, -2.96589568540237556e-05 * daysPerYear,
			4.36624404335156298e-05 * solarMass,
		},
		{
			1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
			2.68067772490389322e-03 * daysPerYear, 1.62824170038242295e-03 * daysPerYear, -9.51592254519715870e-05 * daysPerYear,
			5.15138902046611451e-05 * solarMass,
		},
	}
	var px, py, pz float64
	for i := 0; i < 5; i++ {
		px = px + float64(b[i].vx*b[i].mass)
		py = py + float64(b[i].vy*b[i].mass)
		pz = pz + float64(b[i].vz*b[i].mass)
	}
	b[0].vx = -px / solarMass
	b[0].vy = -py / solarMass
	b[0].vz = -pz / solarMass
	return b
}

func energy(b *[5]body) float64 {
	e := 0.0
	for i := 0; i < 5; i++ {
		v2 := float64(b[i].vx*b[i].vx) + float64(b[i].vy*b[i].vy) + float64(b[i].vz*b[i].vz)
		e = e + float64(float64(0.5*b[i].mass)*v2)
		for j := i + 1; j < 5; j++ {
			dx, dy, dz := b[i].x-b[j].x, b[i].y-b[j].y, b[i].z-b[j].z
			dist := sqrtNR(float64(dx*dx) + float64(dy*dy) + float64(dz*dz))
			e = e - float64(b[i].mass*b[j].mass)/dist
		}
	}
	return e
}

func advance(b *[5]body, dt float64) {
	for i := 0; i < 5; i++ {
		for j := i + 1; j < 5; j++ {
			dx, dy, dz := b[i].x-b[j].x, b[i].y-b[j].y, b[i].z-b[j].z
			dsq := float64(dx*dx) + float64(dy*dy) + float64(dz*dz)
			dist := sqrtNR(dsq)
			mag := dt / float64(dsq*dist)
			mj, mi := b[j].mass*mag, b[i].mass*mag
			b[i].vx = b[i].vx - float64(dx*mj)
			b[i].vy = b[i].vy - float64(dy*mj)
			b[i].vz = b[i].vz - float64(dz*mj)
			b[j].vx = b[j].vx + float64(dx*mi)
			b[j].vy = b[j].vy + float64(dy*mi)
			b[j].vz = b[j].vz + float64(dz*mi)
		}
	}
	for k := 0; k < 5; k++ {
		b[k].x = b[k].x + float64(dt*b[k].vx)
		b[k].y = b[k].y + float64(dt*b[k].vy)
		b[k].z = b[k].z + float64(dt*b[k].vz)
	}
}

func runOnce(steps int) uint64 {
	b := makeBodies()
	e0 := energy(&b)
	for s := 0; s < steps; s++ {
		advance(&b, 0.01)
	}
	e1 := energy(&b)
	return math.Float64bits(e0) ^ math.Float64bits(e1) ^ math.Float64bits(b[1].x)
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
	steps := atoi(3, 100000)
	var last uint64
	for w := 0; w < warmup; w++ {
		last = runOnce(steps)
	}
	for r := 0; r < reps; r++ {
		t0 := time.Now()
		last = runOnce(steps)
		fmt.Printf("RUN_MS=%.6f\n", float64(time.Since(t0).Nanoseconds())/1e6)
	}
	fmt.Printf("CHECKSUM=%016x\n", last)
}
