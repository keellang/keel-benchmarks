use std::env;
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::sync::{Condvar, Mutex};
use std::thread;
use std::time::Instant;

const FNV_OFFSET: u64 = 0xcbf29ce484222325;
const FNV_PRIME: u64 = 1099511628211;

#[inline]
fn fnv_mix(h: u64, v: u64) -> u64 {
    (h ^ v).wrapping_mul(FNV_PRIME)
}

#[inline]
fn burn(seed: i64, iters: i64) -> u64 {
    let mut z = (seed as u64).wrapping_add(0x9e3779b97f4a7c15);
    for _ in 0..iters {
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z = z ^ (z >> 31);
    }
    z
}

fn build_costs(n: usize, base_iters: i64, mode: i32) -> Vec<i64> {
    let total = (n as i64) * base_iters;
    let heavy_n = if mode == 1 { (n + 9) / 10 } else if mode == 2 { n.min(4) } else { n };
    let light_n = n - heavy_n;
    let heavy_total = if mode == 1 { (total * 55) / 100 } else if mode == 2 { (total * 75) / 100 } else { total };
    let light_total = total - heavy_total;
    let h_each = if heavy_n > 0 { heavy_total / (heavy_n as i64) } else { 1 };
    let l_each = if light_n > 0 { light_total / (light_n as i64) } else { 1 };
    let rem = total - (h_each * (heavy_n as i64) + l_each * (light_n as i64));
    (0..n)
        .map(|i| {
            let raw = if i < heavy_n { h_each } else { l_each };
            let c = if i == 0 { raw + rem } else { raw };
            c.max(1)
        })
        .collect()
}

struct JobState {
    gen: u64,
    pending: usize,
    stop: bool,
    mode: u8,
    len: usize,
    inner_n: usize,
    base_iters: i64,
    costs_ptr: usize,
    out_ptr: usize,
}

struct Pool {
    mu: Mutex<JobState>,
    wcv: Condvar,
    dcv: Condvar,
    next_idx: AtomicUsize,
    workers: usize,
}

impl Pool {
    fn work(&self, mode: u8, len: usize, inner_n: usize, base_iters: i64, costs_ptr: usize, out_ptr: usize) {
        let out = out_ptr as *const AtomicU64;
        let costs = costs_ptr as *const i64;
        loop {
            let i = self.next_idx.fetch_add(1, Ordering::Relaxed);
            if i >= len { break; }
            unsafe {
                if mode == 0 {
                    (*out.add(i)).store(burn(i as i64, *costs.add(i)), Ordering::Relaxed);
                } else {
                    let mut sum = 0u64;
                    for x in 0..inner_n {
                        sum = sum.wrapping_add(burn((i as i64) * 1000 + (x as i64), base_iters));
                    }
                    (*out.add(i)).store(sum, Ordering::Relaxed);
                }
            }
        }
    }

    fn run_job(&self, mode: u8, len: usize, inner_n: usize, base_iters: i64, costs: &[i64], out: &[AtomicU64]) {
        let costs_ptr = costs.as_ptr() as usize;
        let out_ptr = out.as_ptr() as usize;
        {
            let mut g = self.mu.lock().unwrap();
            g.mode = mode;
            g.len = len;
            g.inner_n = inner_n;
            g.base_iters = base_iters;
            g.costs_ptr = costs_ptr;
            g.out_ptr = out_ptr;
            self.next_idx.store(0, Ordering::Relaxed);
            g.pending = self.workers - 1;
            g.gen += 1;
            self.wcv.notify_all();
        }
        self.work(mode, len, inner_n, base_iters, costs_ptr, out_ptr);
        let mut g = self.mu.lock().unwrap();
        while g.pending > 0 {
            g = self.dcv.wait(g).unwrap();
        }
    }
}

fn hash_atomics(xs: &[AtomicU64], len: usize) -> u64 {
    let mut h = FNV_OFFSET;
    for v in &xs[..len] { h = fnv_mix(h, v.load(Ordering::Relaxed)); }
    h
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let n: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(256);
    let base_iters: i64 = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(64);
    let workers = thread::available_parallelism().map(|p| p.get()).unwrap_or(1).min(64).max(1);
    let c_unif = build_costs(n, base_iters, 0);
    let c_mod = build_costs(n, base_iters, 1);
    let c_heavy = build_costs(n, base_iters, 2);
    let groups = 16;
    let inner_n = (n / 16).max(16);
    let out: Vec<AtomicU64> = (0..n.max(groups)).map(|_| AtomicU64::new(0)).collect();

    let pool = Pool {
        mu: Mutex::new(JobState {
            gen: 0, pending: 0, stop: false, mode: 0, len: 0, inner_n: 0, base_iters: 0, costs_ptr: 0, out_ptr: 0,
        }),
        wcv: Condvar::new(),
        dcv: Condvar::new(),
        next_idx: AtomicUsize::new(0),
        workers,
    };

    let mut last = 0u64;
    thread::scope(|s| {
        for _ in 1..workers {
            s.spawn(|| {
                let mut seen = 0u64;
                loop {
                    let (mode, len, in_n, bi, cp, op) = {
                        let mut g = pool.mu.lock().unwrap();
                        while g.gen == seen && !g.stop {
                            g = pool.wcv.wait(g).unwrap();
                        }
                        if g.stop { return; }
                        seen = g.gen;
                        (g.mode, g.len, g.inner_n, g.base_iters, g.costs_ptr, g.out_ptr)
                    };
                    pool.work(mode, len, in_n, bi, cp, op);
                    let mut g = pool.mu.lock().unwrap();
                    g.pending -= 1;
                    if g.pending == 0 { pool.dcv.notify_one(); }
                }
            });
        }

        for _ in 0..warmup {
            pool.run_job(0, n, inner_n, base_iters, &c_unif, &out); let h1 = hash_atomics(&out, n);
            pool.run_job(0, n, inner_n, base_iters, &c_mod, &out); let h2 = hash_atomics(&out, n);
            pool.run_job(0, n, inner_n, base_iters, &c_heavy, &out); let h3 = hash_atomics(&out, n);
            pool.run_job(1, groups, inner_n, base_iters, &c_unif, &out); let h4 = hash_atomics(&out, groups);
            last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4);
        }
        for _ in 0..runs {
            let t0 = Instant::now();
            pool.run_job(0, n, inner_n, base_iters, &c_unif, &out); let h1 = hash_atomics(&out, n);
            let t1 = Instant::now();
            pool.run_job(0, n, inner_n, base_iters, &c_mod, &out); let h2 = hash_atomics(&out, n);
            let t2 = Instant::now();
            pool.run_job(0, n, inner_n, base_iters, &c_heavy, &out); let h3 = hash_atomics(&out, n);
            let t3 = Instant::now();
            pool.run_job(1, groups, inner_n, base_iters, &c_unif, &out); let h4 = hash_atomics(&out, groups);
            let t4 = Instant::now();
            last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4);
            println!("PHASE_MS=uniform={:.6}", (t1 - t0).as_secs_f64() * 1e3);
            println!("PHASE_MS=mod_skew={:.6}", (t2 - t1).as_secs_f64() * 1e3);
            println!("PHASE_MS=heavy_skew={:.6}", (t3 - t2).as_secs_f64() * 1e3);
            println!("PHASE_MS=nested={:.6}", (t4 - t3).as_secs_f64() * 1e3);
            println!("RUN_MS={:.6}", (t4 - t0).as_secs_f64() * 1e3);
        }
        {
            let mut g = pool.mu.lock().unwrap();
            g.stop = true;
            pool.wcv.notify_all();
        }
    });
    println!("CHECKSUM={:016x}", last);
}
