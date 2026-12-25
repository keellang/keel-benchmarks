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

#[derive(Clone)]
struct GraphNode {
    tag: i64,
    a: i64,
    _b: i64,
    payload: Vec<u8>,
    next: Option<Box<GraphNode>>,
}

fn make_blob(seed: u64, size_bytes: usize) -> Vec<u8> {
    let n_words = size_bytes / 8;
    let mut d = Vec::with_capacity(n_words * 8);
    for i in 0..n_words {
        let v = sm64(seed.wrapping_mul(131).wrapping_add(i as u64));
        d.extend_from_slice(&v.to_le_bytes());
    }
    d
}

fn make_chain(seed: u64, depth: i32, blob_bytes: usize) -> Box<GraphNode> {
    let mut cur = Box::new(GraphNode {
        tag: (seed & 0xFFFF) as i64,
        a: seed as i64,
        _b: seed.wrapping_mul(3) as i64,
        payload: make_blob(seed, blob_bytes),
        next: None,
    });
    for d in 1..depth {
        let s = seed.wrapping_add((d as u64).wrapping_mul(17));
        cur = Box::new(GraphNode {
            tag: (s & 0xFFFF) as i64,
            a: s as i64,
            _b: d as i64,
            payload: make_blob(s, 64),
            next: Some(cur),
        });
    }
    cur
}

fn hash_node(n: &GraphNode) -> u64 {
    let mut h = FNV_OFFSET;
    let mut cur = Some(n);
    while let Some(node) = cur {
        h = fnv_mix(h, node.tag as u64);
        h = fnv_mix(h, node.a as u64);
        h = fnv_mix(h, node.payload.len() as u64);
        if !node.payload.is_empty() {
            h = fnv_mix(h, node.payload[0] as u64);
            h = fnv_mix(h, node.payload[node.payload.len() - 1] as u64);
        }
        cur = node.next.as_deref();
    }
    h
}

fn survival_phase(rounds: usize, items: usize, survive_pct: usize, blob_bytes: usize) -> u64 {
    const RING_CAP: usize = 256;
    let empty = Box::new(GraphNode {
        tag: 0,
        a: 0,
        _b: 0,
        payload: Vec::new(),
        next: None,
    });
    let mut ring: Vec<Option<Box<GraphNode>>> = (0..RING_CAP).map(|_| None).collect();
    let mut keep_count: usize = 0;
    let mut h = FNV_OFFSET;
    for r in 0..rounds {
        for i in 0..items {
            let seed = (r as u64)
                .wrapping_mul(100003)
                .wrapping_add((i as u64).wrapping_mul(37))
                .wrapping_add(survive_pct as u64);
            let bsz = if (i & 31) == 0 { blob_bytes } else { 128 };
            let node = make_chain(seed, 4, bsz);
            if ((i * 29 + r * 13) % 100) < survive_pct {
                let slot = keep_count & (RING_CAP - 1);
                ring[slot] = Some(node);
                keep_count += 1;
            } else {
                h = fnv_mix(h, (node.tag as u64) ^ (node.payload.len() as u64));
            }
        }
        if (r & 3) == 3 {
            for s in 0..RING_CAP {
                if (s & 1) == 0 {
                    ring[s] = None;
                }
            }
        }
    }
    for slot in &ring {
        let node = slot.as_deref().unwrap_or(empty.as_ref());
        h = fnv_mix(h, hash_node(node));
    }
    fnv_mix(h, keep_count as u64)
}

#[derive(Clone, Copy)]
struct Boxed {
    val: i64,
    tag: i64,
}

fn remset_phase(arr_len: usize, mut_rounds: usize) -> u64 {
    let mut table: Vec<Box<Boxed>> = (0..arr_len)
        .map(|i| Box::new(Boxed { val: i as i64, tag: (i & 255) as i64 }))
        .collect();
    for p in 0..12u64 {
        let tmp = make_blob(p + 999, 4194304 / 16);
        std::hint::black_box(tmp.len());
    }
    let mut h = FNV_OFFSET;
    for r in 0..mut_rounds {
        let i1 = (r * 997 + 17) % arr_len;
        let i2 = (r * 1301 + 53) % arr_len;
        table[i1] = Box::new(Boxed { val: (r * 3 + 1) as i64, tag: (i1 & 255) as i64 });
        table[i2] = Box::new(Boxed { val: (r * 5 + 2) as i64, tag: (i2 & 255) as i64 });
        for k in 0..32usize {
            let tr = make_chain((r * 1000 + k) as u64, 2, 16384);
            h = fnv_mix(h, tr.tag as u64);
        }
    }
    for item in &table {
        h = fnv_mix(h, (item.val ^ item.tag) as u64);
    }
    h
}

fn fat_handle_phase(churn_rounds: usize) -> u64 {
    let buf = make_blob(424242, 16384);
    let sl = &buf[512..4608];
    let bias = (sl[0] as i64) + 7;
    let nested = |x: i64| -> i64 {
        let inner = |y: i64| y.wrapping_add(bias);
        inner(x.wrapping_mul(3))
    };
    let mut acc: i64 = 0;
    for r in 0..churn_rounds {
        let mut tmp = Vec::with_capacity(64);
        for j in 0..64 {
            tmp.push(nested((r * 64 + j) as i64));
        }
        acc = acc.wrapping_add(tmp.len() as i64 + tmp[0]);
    }
    let mut h = fnv_mix(FNV_OFFSET, acc as u64);
    let mut i = 0;
    while i < sl.len() {
        h = fnv_mix(h, (sl[i] as u64).wrapping_add(i as u64));
        i += 8;
    }
    h
}

fn major_gc_wave_phase(waves: usize, wave_blobs: usize, blob_bytes: usize) -> u64 {
    let mut h = FNV_OFFSET;
    for w in 0..waves {
        let mut keep = Vec::with_capacity(wave_blobs);
        for i in 0..wave_blobs {
            keep.push(make_blob((w as u64).wrapping_mul(10007).wrapping_add(i as u64), blob_bytes));
        }
        for b in &keep {
            if !b.is_empty() {
                h = fnv_mix(h, (b[0] ^ b[b.len() - 1]) as u64 ^ (b.len() as u64));
            }
        }
    }
    h
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let rounds: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(12);
    let items: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(256);
    let blob_bytes: usize = args.get(5).and_then(|s| s.parse().ok()).unwrap_or(65536);
    let rem_len: usize = args.get(6).and_then(|s| s.parse().ok()).unwrap_or(16384);
    let major_waves: usize = args.get(7).and_then(|s| s.parse().ok()).unwrap_or(4);
    let wave_blobs: usize = args.get(8).and_then(|s| s.parse().ok()).unwrap_or(128);
    let wave_blob_bytes: usize = args.get(9).and_then(|s| s.parse().ok()).unwrap_or(131072);

    let mut last = 0u64;
    for _ in 0..warmup {
        let h1 = survival_phase(rounds, items, 1, blob_bytes);
        let h2 = survival_phase(rounds, items, 25, blob_bytes);
        let h3 = survival_phase(rounds, items, 75, blob_bytes);
        let h4 = remset_phase(rem_len, 40);
        let h5 = fat_handle_phase(200);
        let h6 = major_gc_wave_phase(major_waves, wave_blobs, wave_blob_bytes);
        last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4), h5), h6);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        let h1 = survival_phase(rounds, items, 1, blob_bytes);
        let h2 = survival_phase(rounds, items, 25, blob_bytes);
        let h3 = survival_phase(rounds, items, 75, blob_bytes);
        let t1 = Instant::now();
        let h4 = remset_phase(rem_len, 40);
        let t2 = Instant::now();
        let h5 = fat_handle_phase(200);
        let t3 = Instant::now();
        let h6 = major_gc_wave_phase(major_waves, wave_blobs, wave_blob_bytes);
        let t4 = Instant::now();
        last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4), h5), h6);
        println!("PHASE_MS=survival={:.6}", (t1 - t0).as_secs_f64() * 1e3);
        println!("PHASE_MS=remset={:.6}", (t2 - t1).as_secs_f64() * 1e3);
        println!("PHASE_MS=fat_handle={:.6}", (t3 - t2).as_secs_f64() * 1e3);
        println!("PHASE_MS=major_waves={:.6}", (t4 - t3).as_secs_f64() * 1e3);
        println!("RUN_MS={:.6}", (t4 - t0).as_secs_f64() * 1e3);
    }
    println!("CHECKSUM={:016x}", last);
}
