use std::env;
use std::time::Instant;

const FNV_OFFSET: u64 = 0xcbf29ce484222325;
const FNV_PRIME: u64 = 1099511628211;

#[inline]
fn fnv_mix(h: u64, v: u64) -> u64 {
    (h ^ v).wrapping_mul(FNV_PRIME)
}

#[inline]
fn sm64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

fn k_forward(a: &[i64], b: &[i64], n: usize) -> u64 {
    let mut acc = 0u64;
    for i in 0..n { acc = acc.wrapping_add(a[i].wrapping_add(b[i]) as u64); }
    acc
}

fn k_reverse(a: &[i64], b: &[i64], n: usize) -> u64 {
    let mut acc = 0u64;
    let mut i = n;
    while i > 0 { i -= 1; acc = acc.wrapping_add(a[i].wrapping_add(b[i]) as u64); }
    acc
}

fn k_stride2(a: &[i64], b: &[i64], n: usize) -> u64 {
    let mut acc = 0u64;
    let mut i = 0;
    while i < n { acc = acc.wrapping_add(a[i].wrapping_add(b[i]) as u64); i += 2; }
    acc
}

fn k_offset(a: &[i64], b: &[i64], n: usize) -> u64 {
    let mut acc = 0u64;
    for i in 0..(n - 1) { acc = acc.wrapping_add(a[i + 1].wrapping_sub(b[i]) as u64); }
    acc
}

fn k_conditional(a: &[i64], b: &[i64], n: usize) -> u64 {
    let mut acc = 0u64;
    for i in 0..n {
        acc = acc.wrapping_add(if a[i] > b[i] { a[i] - b[i] } else { b[i] - a[i] } as u64);
    }
    acc
}

fn k_flat2d(a: &[i64], rows: usize, cols: usize) -> u64 {
    let mut acc = 0u64;
    for r in 0..rows {
        let base = r * cols;
        for c in 0..cols {
            acc = acc.wrapping_add((a[base + c] as u64).wrapping_mul((r + 1) as u64));
        }
    }
    acc
}

fn k_simd_stream(buf: &[u8]) -> u64 {
    let mut acc = 0u64;
    #[cfg(target_arch = "x86_64")]
    unsafe {
        use std::arch::x86_64::*;
        let bias = _mm_set1_epi8(3);
        let zero = _mm_setzero_si128();
        let mut off = 0;
        while off + 16 <= buf.len() {
            let v = _mm_adds_epu8(_mm_loadu_si128(buf.as_ptr().add(off) as *const __m128i), bias);
            let s = _mm_sad_epu8(v, zero);
            acc = acc
                .wrapping_add(_mm_cvtsi128_si64(s) as u64)
                .wrapping_add(_mm_cvtsi128_si64(_mm_srli_si128(s, 8)) as u64);
            off += 16;
        }
        return acc;
    }
    #[cfg(not(target_arch = "x86_64"))]
    {
        for chunk in buf.chunks_exact(16) {
            for &x in chunk {
                acc = acc.wrapping_add(x.saturating_add(3) as u64);
            }
        }
        acc
    }
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let n: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(65536);
    let reps: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(8);
    let cols = 64;
    let rows = n / cols;
    let a: Vec<i64> = (0..n).map(|i| (sm64(101 + i as u64) & 0xFFFF) as i64).collect();
    let b: Vec<i64> = (0..n).map(|i| (sm64(202 + i as u64) & 0xFFFF) as i64).collect();
    let sb: Vec<u8> = (0..n).map(|i| (sm64(i as u64) & 255) as u8).collect();

    let mut last = 0u64;
    for _ in 0..warmup {
        let (mut s1, mut s2, mut s3, mut s4, mut s5, mut s6, mut s7) = (0u64, 0u64, 0u64, 0u64, 0u64, 0u64, 0u64);
        for _ in 0..reps {
            s1 = s1.wrapping_add(k_forward(&a, &b, n));
            s2 = s2.wrapping_add(k_reverse(&a, &b, n));
            s3 = s3.wrapping_add(k_stride2(&a, &b, n));
            s4 = s4.wrapping_add(k_offset(&a, &b, n));
            s5 = s5.wrapping_add(k_conditional(&a, &b, n));
            s6 = s6.wrapping_add(k_flat2d(&a, rows, cols));
            s7 = s7.wrapping_add(k_simd_stream(&sb));
        }
        last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, s1), s2), s3), s4), s5), s6), s7);
    }
    for _ in 0..runs {
        let (mut s1, mut s2, mut s3, mut s4, mut s5, mut s6, mut s7) = (0u64, 0u64, 0u64, 0u64, 0u64, 0u64, 0u64);
        let t0 = Instant::now();
        for _ in 0..reps { s1 = s1.wrapping_add(k_forward(&a, &b, n)); }
        let t1 = Instant::now();
        for _ in 0..reps { s2 = s2.wrapping_add(k_reverse(&a, &b, n)); }
        let t2 = Instant::now();
        for _ in 0..reps { s3 = s3.wrapping_add(k_stride2(&a, &b, n)); }
        let t3 = Instant::now();
        for _ in 0..reps { s4 = s4.wrapping_add(k_offset(&a, &b, n)); }
        let t4 = Instant::now();
        for _ in 0..reps { s5 = s5.wrapping_add(k_conditional(&a, &b, n)); }
        let t5 = Instant::now();
        for _ in 0..reps { s6 = s6.wrapping_add(k_flat2d(&a, rows, cols)); }
        let t6 = Instant::now();
        for _ in 0..reps { s7 = s7.wrapping_add(k_simd_stream(&sb)); }
        let t7 = Instant::now();
        last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, s1), s2), s3), s4), s5), s6), s7);
        println!("PHASE_MS=forward={:.6}", (t1 - t0).as_secs_f64() * 1e3);
        println!("PHASE_MS=reverse={:.6}", (t2 - t1).as_secs_f64() * 1e3);
        println!("PHASE_MS=stride2={:.6}", (t3 - t2).as_secs_f64() * 1e3);
        println!("PHASE_MS=offset={:.6}", (t4 - t3).as_secs_f64() * 1e3);
        println!("PHASE_MS=conditional={:.6}", (t5 - t4).as_secs_f64() * 1e3);
        println!("PHASE_MS=flat2d={:.6}", (t6 - t5).as_secs_f64() * 1e3);
        println!("PHASE_MS=simd_stream={:.6}", (t7 - t6).as_secs_f64() * 1e3);
        println!("RUN_MS={:.6}", (t7 - t0).as_secs_f64() * 1e3);
    }
    println!("CHECKSUM={:016x}", last);
}
