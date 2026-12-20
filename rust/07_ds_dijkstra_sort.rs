use std::env;
use std::time::Instant;

const FNV_OFFSET: u64 = 14695981039346656037;
const FNV_PRIME: u64 = 1099511628211;

#[inline(always)]
fn fnv_mix(h: u64, v: u64) -> u64 { (h ^ v).wrapping_mul(FNV_PRIME) }

#[inline(always)]
fn xorshift64(mut s: u64) -> u64 {
    s ^= s << 13;
    s ^= s >> 7;
    s ^= s << 17;
    s
}

fn run_sieve(limit: usize) -> u64 {
    let mut is_comp = vec![0u8; limit + 1];
    let mut p = 2;
    while p * p <= limit {
        if is_comp[p] == 0 {
            let mut m = p * p;
            while m <= limit { is_comp[m] = 1; m += p; }
        }
        p += 1;
    }
    let mut h = FNV_OFFSET;
    let mut count = 0u64;
    for k in 2..=limit {
        if is_comp[k] == 0 {
            count += 1;
            h = fnv_mix(h, k as u64);
        }
    }
    fnv_mix(h, count)
}

fn run_mergesort(n: usize) -> u64 {
    let mut a = vec![0i64; n];
    let mut b = vec![0i64; n];
    let mut st = 0x123456789ABCDEFu64;
    for i in 0..n {
        st = xorshift64(st);
        a[i] = (st & 0x7FFFFFFF) as i64;
    }
    let mut width = 1;
    while width < n {
        let mut left = 0;
        while left < n {
            let mid = (left + width).min(n);
            let right = (left + width * 2).min(n);
            let (mut p, mut q, mut dst) = (left, mid, left);
            while p < mid && q < right {
                if a[p] <= a[q] { b[dst] = a[p]; p += 1; } else { b[dst] = a[q]; q += 1; }
                dst += 1;
            }
            while p < mid { b[dst] = a[p]; p += 1; dst += 1; }
            while q < right { b[dst] = a[q]; q += 1; dst += 1; }
            a[left..right].copy_from_slice(&b[left..right]);
            left += width * 2;
        }
        width *= 2;
    }
    let mut h = FNV_OFFSET;
    for j in 0..n {
        if j > 0 && a[j - 1] > a[j] { panic!("sort"); }
        if (j & 63) == 0 { h = fnv_mix(h, a[j] as u64); }
    }
    fnv_mix(h, a[n - 1] as u64)
}

fn heap_push(hk: &mut Vec<i64>, hv: &mut Vec<usize>, key: i64, val: usize) {
    let mut idx = hk.len();
    hk.push(key);
    hv.push(val);
    while idx > 0 {
        let par = (idx - 1) >> 1;
        if hk[par] <= hk[idx] { break; }
        hk.swap(par, idx);
        hv.swap(par, idx);
        idx = par;
    }
}

fn heap_pop(hk: &mut Vec<i64>, hv: &mut Vec<usize>) -> (i64, usize) {
    let top = (hk[0], hv[0]);
    let lk = hk.pop().unwrap();
    let lv = hv.pop().unwrap();
    let len = hk.len();
    if len > 0 {
        hk[0] = lk;
        hv[0] = lv;
        let mut idx = 0;
        loop {
            let l = idx * 2 + 1;
            if l >= len { break; }
            let r = l + 1;
            let best = if r < len && hk[r] < hk[l] { r } else { l };
            if hk[idx] <= hk[best] { break; }
            hk.swap(idx, best);
            hv.swap(idx, best);
            idx = best;
        }
    }
    top
}

fn run_dijkstra(v_count: usize) -> u64 {
    let deg = 6;
    let mut to = Vec::with_capacity(v_count * deg);
    let mut wt = Vec::with_capacity(v_count * deg);
    let mut st = 0x517CC1B727220A95u64;
    for _ in 0..v_count {
        for _ in 0..deg {
            st = xorshift64(st);
            to.push(((st & 0x7FFFFFFF) as usize) % v_count);
            st = xorshift64(st);
            wt.push(((st & 0x7FFFFFFF) % 997 + 1) as i64);
        }
    }
    const INF: i64 = 1_000_000_000_000;
    let mut dist = vec![INF; v_count];
    let mut hk = Vec::with_capacity(1024);
    let mut hv = Vec::with_capacity(1024);
    let mut h = FNV_OFFSET;
    for s_idx in 0..4 {
        let src = (s_idx * (v_count / 4)) % v_count;
        dist.fill(INF);
        dist[src] = 0;
        hk.clear(); hv.clear();
        heap_push(&mut hk, &mut hv, 0, src);
        while !hk.is_empty() {
            let (d, cur) = heap_pop(&mut hk, &mut hv);
            if d <= dist[cur] {
                let base = cur * deg;
                for e in 0..deg {
                    let nxt = to[base + e];
                    let nd = d + wt[base + e];
                    if nd < dist[nxt] {
                        dist[nxt] = nd;
                        heap_push(&mut hk, &mut hv, nd, nxt);
                    }
                }
            }
        }
        for &d in &dist {
            if d < INF { h = fnv_mix(h, d as u64); }
        }
    }
    h
}

fn run_once() -> u64 {
    run_sieve(200_000) ^ run_mergesort(65_536) ^ run_dijkstra(2048)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let reps: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(5);
    let mut last = 0u64;
    for _ in 0..warmup { last = run_once(); }
    for _ in 0..reps {
        let t0 = Instant::now();
        last = run_once();
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }
    println!("CHECKSUM={:016x}", last);
}
