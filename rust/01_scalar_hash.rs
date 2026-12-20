use std::env;
use std::time::Instant;

const IV: [u64; 8] = [
    0x6a09e667f3bcc908, 0xbb67ae8584caa73b,
    0x3c6ef372fe94f82b, 0xa54ff53a5f1d36f1,
    0x510e527fade682d1, 0x9b05688c2b3e6c1f,
    0x1f83d9abfb41bd6b, 0x5be0cd19137e2179,
];

const SIGMA: [[usize; 16]; 10] = [
    [ 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15],
    [14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3],
    [11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4],
    [ 7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8],
    [ 9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13],
    [ 2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9],
    [12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11],
    [13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10],
    [ 6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5],
    [10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0],
];

#[inline(always)]
fn g(v: &mut [u64; 16], a: usize, b: usize, c: usize, d: usize, x: u64, y: u64) {
    v[a] = v[a].wrapping_add(v[b]).wrapping_add(x);
    v[d] = (v[d] ^ v[a]).rotate_right(32);
    v[c] = v[c].wrapping_add(v[d]);
    v[b] = (v[b] ^ v[c]).rotate_right(24);
    v[a] = v[a].wrapping_add(v[b]).wrapping_add(y);
    v[d] = (v[d] ^ v[a]).rotate_right(16);
    v[c] = v[c].wrapping_add(v[d]);
    v[b] = (v[b] ^ v[c]).rotate_right(63);
}

fn blake2b_256_xor_first(data: &[u8], salt: u64) -> u64 {
    let mut h = IV;
    h[0] ^= 0x01010020;
    let total = data.len();
    let mut offset = 0usize;
    loop {
        let last = total - offset <= 128;
        let end_pos = if last { total } else { offset + 128 };
        let flag = if last { !0u64 } else { 0u64 };
        let mut m = [0u64; 16];
        if end_pos - offset == 128 {
            let chunk = &data[offset..offset + 128];
            for i in 0..16 {
                m[i] = u64::from_le_bytes(chunk[i * 8..i * 8 + 8].try_into().unwrap());
            }
        } else {
            let mut blk = [0u8; 128];
            blk[..end_pos - offset].copy_from_slice(&data[offset..end_pos]);
            for i in 0..16 {
                m[i] = u64::from_le_bytes(blk[i * 8..i * 8 + 8].try_into().unwrap());
            }
        }
        if offset == 0 {
            m[0] ^= salt & 255;
        }
        let mut v = [0u64; 16];
        v[..8].copy_from_slice(&h);
        v[8..].copy_from_slice(&IV);
        v[12] ^= end_pos as u64;
        v[14] ^= flag;

        for r in 0..12 {
            let s = &SIGMA[r % 10];
            g(&mut v, 0, 4, 8, 12, m[s[0]], m[s[1]]);
            g(&mut v, 1, 5, 9, 13, m[s[2]], m[s[3]]);
            g(&mut v, 2, 6, 10, 14, m[s[4]], m[s[5]]);
            g(&mut v, 3, 7, 11, 15, m[s[6]], m[s[7]]);
            g(&mut v, 0, 5, 10, 15, m[s[8]], m[s[9]]);
            g(&mut v, 1, 6, 11, 12, m[s[10]], m[s[11]]);
            g(&mut v, 2, 7, 8, 13, m[s[12]], m[s[13]]);
            g(&mut v, 3, 4, 9, 14, m[s[14]], m[s[15]]);
        }
        for i in 0..8 {
            h[i] ^= v[i] ^ v[i + 8];
        }
        if last { break; }
        offset += 128;
    }
    h[0] ^ h[1] ^ h[2] ^ h[3]
}

fn make_buffer(size: usize) -> Vec<u8> {
    let mut buf = Vec::with_capacity(size);
    let mut state: u64 = 0x123456789abcdef0;
    for _ in (0..size).step_by(8) {
        state = state.wrapping_add(0x9e3779b97f4a7c15);
        let mut z = state;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^= z >> 31;
        buf.extend_from_slice(&z.to_le_bytes());
    }
    buf
}

fn scalar_kernel(rounds: i32) -> u64 {
    let mut acc: u64 = 0x8000000000000000;
    let mut f: f64 = -0.0;
    for i in 0..rounds {
        let sh = (i & 63) as u32;
        acc = acc.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        acc = acc ^ (acc >> sh) ^ (acc << (63 - sh));
        let x = ((i & 1023) - 512) as f64 * 0.0009765625;
        f = f * 0.5 + (x * x - 0.125) * 0.25;
    }
    let fi = if f > 0.0 { 1 } else if f < 0.0 { 2 } else { 3 };
    acc ^ fi
}

fn run_once(buf: &[u8], hash_reps: usize, scalar_reps: i32) -> u64 {
    let mut acc = 0u64;
    for i in 0..hash_reps {
        acc ^= blake2b_256_xor_first(buf, i as u64);
    }
    acc ^ scalar_kernel(scalar_reps)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let hash_reps: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(4);
    let buf = make_buffer(1048576);
    let scalar_reps = 1_000_000;
    let mut last = 0u64;
    for _ in 0..warmup {
        last = run_once(&buf, hash_reps, scalar_reps);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        last = run_once(&buf, hash_reps, scalar_reps);
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }
    println!("CHECKSUM={:016x}", last);
}
