use std::env;
use std::time::Instant;

fn fannkuch(n: usize) -> u64 {
    let mut p = [0usize; 32];
    let mut q = [0usize; 32];
    let mut s = [0usize; 32];
    for i in 0..n { p[i] = i; q[i] = i; s[i] = i; }
    let mut sign: i32 = 1;
    let mut max_flips: i32 = 0;
    let mut sum: i32 = 0;
    loop {
        let mut q0 = p[0];
        if q0 != 0 {
            for k in 1..n { q[k] = p[k]; }
            let mut flips = 1i32;
            loop {
                let qq = q[q0];
                if qq == 0 {
                    sum += sign * flips;
                    if flips > max_flips { max_flips = flips; }
                    break;
                }
                q[q0] = q0;
                if q0 >= 3 {
                    let (mut lo, mut hi) = (1, q0 - 1);
                    while lo < hi {
                        q.swap(lo, hi);
                        lo += 1; hi -= 1;
                    }
                }
                q0 = qq;
                flips += 1;
            }
        }
        if sign == 1 {
            p.swap(0, 1);
            sign = -1;
        } else {
            p.swap(1, 2);
            sign = 1;
            let mut idx = 2;
            while idx < n {
                let sx = s[idx];
                if sx != 0 { s[idx] = sx - 1; break; }
                if idx == n - 1 {
                    return ((sum as u32) as u64) | (((max_flips as u32) as u64) << 32);
                }
                s[idx] = idx;
                let t0 = p[0];
                for m in 0..=idx { p[m] = p[m + 1]; }
                p[idx + 1] = t0;
                idx += 1;
            }
        }
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let reps: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(5);
    let n: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(9);
    let mut last = 0u64;
    for _ in 0..warmup { last = fannkuch(n); }
    for _ in 0..reps {
        let t0 = Instant::now();
        last = fannkuch(n);
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }
    println!("CHECKSUM={:016x}", last);
}
