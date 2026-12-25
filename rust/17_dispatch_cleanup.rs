use std::env;
use std::sync::atomic::{AtomicI64, Ordering};
use std::time::Instant;

const FNV_OFFSET: u64 = 0xcbf29ce484222325;
const FNV_PRIME: u64 = 1099511628211;

#[inline]
fn fnv_mix(h: u64, v: u64) -> u64 {
    (h ^ v).wrapping_mul(FNV_PRIME)
}

#[inline]
fn direct_step(x: u64, k: u64) -> u64 {
    x.wrapping_mul(k.wrapping_add(3)).wrapping_add(x >> 2) ^ k.wrapping_mul(17)
}

fn phase_direct(n: usize) -> u64 {
    let mut acc = 17u64;
    for i in 0..n { acc = direct_step(acc, i as u64); }
    acc
}

fn make_adder_closure(base: u64) -> Box<dyn Fn(u64) -> u64> {
    let bias = base.wrapping_mul(7).wrapping_add(3);
    Box::new(move |x| x.wrapping_mul(3).wrapping_add(bias) ^ (x >> 1))
}

fn phase_closure(n: usize) -> u64 {
    let f = make_adder_closure(11);
    let mut acc = 17u64;
    for i in 0..n { acc = f(acc.wrapping_add((i & 255) as u64)); }
    acc
}

fn phase_megamorphic(n: usize) -> u64 {
    let tbl: [fn(u64, u64) -> u64; 8] = [
        |a, b| a.wrapping_add(b.wrapping_mul(3)),
        |a, b| (a ^ b).wrapping_mul(5).wrapping_add(1),
        |a, b| a.wrapping_sub(b).wrapping_add(a >> 3),
        |a, b| a.wrapping_mul(7) ^ b.wrapping_add(13),
        |a, b| a.wrapping_add(19) ^ b.wrapping_mul(11),
        |a, b| a.wrapping_add(b >> 1).wrapping_mul(9),
        |a, b| (a ^ (b << 2)).wrapping_add(29),
        |a, b| a.wrapping_mul(13).wrapping_sub(b.wrapping_mul(2)),
    ];
    let mut acc = 17u64;
    for i in 0..n { acc = tbl[i & 7](acc, i as u64); }
    acc
}

struct Guard<'a>(&'a AtomicI64);
impl Drop for Guard<'_> {
    fn drop(&mut self) { self.0.fetch_add(1, Ordering::Relaxed); }
}

fn cleanup_work(x: u64, do_panic: bool, counter: &AtomicI64) -> u64 {
    let _g = Guard(counter);
    if do_panic {
        panic!("low_freq_err");
    }
    x.wrapping_mul(5).wrapping_add(1)
}

// Note: Rust peer built with -C panic=abort uses Err return on panic-free simulation?
// WAIT: run_bench.py compiles Rust with -C panic=abort, so catch_unwind won't catch panics!
// Match cleanup semantics via Result + Drop RAII instead so it works identically under panic=abort.
fn cleanup_work_res(x: u64, do_err: bool, counter: &AtomicI64) -> Result<u64, &'static str> {
    let _g = Guard(counter);
    if do_err {
        return Err("low_freq_err");
    }
    Ok(x.wrapping_mul(5).wrapping_add(1))
}

fn phase_cleanup(n: usize, err_period: usize) -> u64 {
    let c = AtomicI64::new(0);
    let mut acc = 17u64;
    let mut errs = 0u64;
    for i in 0..n {
        if err_period > 0 && (i % err_period) == 0 {
            match cleanup_work_res(acc, true, &c) {
                Ok(v) => acc = v,
                Err(_) => { errs += 1; acc = acc.wrapping_add(i as u64); }
            }
        } else {
            acc = cleanup_work_res(acc, false, &c).unwrap();
        }
    }
    fnv_mix(fnv_mix(acc, c.load(Ordering::Relaxed) as u64), errs)
}

fn even_f(n: i32, k1: u64, k2: u64) -> u64 {
    if n == 0 { k1 } else { odd_f(n - 1, k1, k2).wrapping_add(n as u64) }
}
fn odd_f(n: i32, k1: u64, k2: u64) -> u64 {
    if n == 0 { k2 } else { even_f(n - 1, k1, k2) ^ (n as u64) }
}
fn phase_mutual(iters: usize) -> u64 {
    let mut acc = 0u64;
    for i in 0..iters {
        let s = (i & 63) as u64;
        acc = fnv_mix(acc, even_f(120, s + 3, s * 5).wrapping_add(odd_f(119, s + 3, s * 5)));
    }
    acc
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let n: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(50000);
    let err_n = n / 10;
    let mut_iters = n / 50;

    let mut last = 0u64;
    for _ in 0..warmup {
        let h1 = phase_direct(n); let h2 = phase_closure(n); let h3 = phase_megamorphic(n);
        let h4 = phase_cleanup(err_n, 100); let h5 = phase_mutual(mut_iters);
        last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4), h5);
    }
    for _ in 0..runs {
        let t0 = Instant::now(); let h1 = phase_direct(n);
        let t1 = Instant::now(); let h2 = phase_closure(n);
        let t2 = Instant::now(); let h3 = phase_megamorphic(n);
        let t3 = Instant::now(); let h4 = phase_cleanup(err_n, 100);
        let t4 = Instant::now(); let h5 = phase_mutual(mut_iters);
        let t5 = Instant::now();
        last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4), h5);
        println!("PHASE_MS=direct={:.6}", (t1 - t0).as_secs_f64() * 1e3);
        println!("PHASE_MS=closure={:.6}", (t2 - t1).as_secs_f64() * 1e3);
        println!("PHASE_MS=megamorphic={:.6}", (t3 - t2).as_secs_f64() * 1e3);
        println!("PHASE_MS=cleanup={:.6}", (t4 - t3).as_secs_f64() * 1e3);
        println!("PHASE_MS=mutual={:.6}", (t5 - t4).as_secs_f64() * 1e3);
        println!("RUN_MS={:.6}", (t5 - t0).as_secs_f64() * 1e3);
    }
    println!("CHECKSUM={:016x}", last);
}
