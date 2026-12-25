use std::collections::HashMap;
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

// Insertion-ordered map using doubly-linked arena + HashMap index (O(1) insert/remove/iterate).
#[derive(Clone)]
struct Node {
    k: i64,
    v: i64,
    prev: Option<usize>,
    next: Option<usize>,
    alive: bool,
}

#[derive(Clone)]
struct OrderedMap {
    map: HashMap<i64, usize>,
    nodes: Vec<Node>,
    free: Vec<usize>,
    head: Option<usize>,
    tail: Option<usize>,
}

impl OrderedMap {
    fn new() -> Self {
        Self { map: HashMap::new(), nodes: Vec::new(), free: Vec::new(), head: None, tail: None }
    }
    fn insert(&mut self, k: i64, v: i64) {
        if let Some(&idx) = self.map.get(&k) {
            self.nodes[idx].v = v;
            return;
        }
        let idx = if let Some(slot) = self.free.pop() {
            self.nodes[slot] = Node { k, v, prev: self.tail, next: None, alive: true };
            slot
        } else {
            let slot = self.nodes.len();
            self.nodes.push(Node { k, v, prev: self.tail, next: None, alive: true });
            slot
        };
        if let Some(t) = self.tail {
            self.nodes[t].next = Some(idx);
        } else {
            self.head = Some(idx);
        }
        self.tail = Some(idx);
        self.map.insert(k, idx);
    }
    fn remove(&mut self, k: i64) -> Option<i64> {
        let idx = self.map.remove(&k)?;
        let (prev, next, v) = {
            let n = &mut self.nodes[idx];
            n.alive = false;
            (n.prev, n.next, n.v)
        };
        if let Some(p) = prev { self.nodes[p].next = next; } else { self.head = next; }
        if let Some(nx) = next { self.nodes[nx].prev = prev; } else { self.tail = prev; }
        self.free.push(idx);
        Some(v)
    }
    fn get(&self, k: i64) -> Option<i64> {
        self.map.get(&k).map(|&idx| self.nodes[idx].v)
    }
    fn len(&self) -> usize {
        self.map.len()
    }
}

fn churn_phase(n: i64, ops: i64) -> u64 {
    let mut m = OrderedMap::new();
    for i in 0..n {
        m.insert(i, sm64(i as u64) as i64);
    }
    let mut h = FNV_OFFSET;
    let mut next_key = n;
    for step in 0..ops {
        let rm_key = ((sm64(step as u64) & 0x7FFFFFFF) % (next_key as u64)) as i64;
        match m.remove(rm_key) {
            Some(old) => h = fnv_mix(h, old as u64),
            None => h = fnv_mix(h, (-1i64) as u64),
        }
        m.insert(next_key, sm64((next_key ^ step) as u64) as i64);
        next_key += 1;
    }
    h = fnv_mix(h, m.len() as u64);
    let mut cur = m.head;
    while let Some(idx) = cur {
        let node = &m.nodes[idx];
        h = fnv_mix(fnv_mix(h, node.k as u64), node.v as u64);
        cur = node.next;
    }
    h
}

fn lookup_miss_phase(n: i64, queries: i64) -> u64 {
    let mut m: HashMap<String, i64> = HashMap::new();
    for i in 0..n {
        m.insert(format!("key_{}", i), i.wrapping_mul(17));
    }
    let mut h = FNV_OFFSET;
    for q in 0..queries {
        let k = if (q & 1) == 0 {
            format!("key_{}", (sm64(q as u64) & 0x7FFFFFFF) % (n as u64))
        } else {
            format!("miss_{}", q)
        };
        match m.get(&k) {
            Some(&v) => h = fnv_mix(h, v as u64),
            None => h = fnv_mix(h, 0x55),
        }
    }
    h
}

fn snapshot_cow_phase(n: i64, mut_count: i64) -> u64 {
    let mut m = OrderedMap::new();
    for i in 0..n {
        m.insert(i, i.wrapping_mul(31));
    }
    let mut h = FNV_OFFSET;
    for k in 0..mut_count {
        let snap = m.clone();
        let target = (k * 37) % n;
        m.insert(target, k.wrapping_mul(131));
        match snap.get(target) {
            Some(v) => h = fnv_mix(h, v as u64),
            None => h = fnv_mix(h, (-7i64) as u64),
        }
    }
    match m.get(0) {
        Some(v) => fnv_mix(h, v as u64),
        None => h,
    }
}

#[derive(Hash, PartialEq, Eq)]
struct NominalKey {
    hi: i64,
    lo: i64,
}

fn nominal_and_tuple_phase(n: i64) -> u64 {
    let mut tm: HashMap<(i64, String), i64> = HashMap::new();
    let mut nm: HashMap<NominalKey, i64> = HashMap::new();
    for i in 0..n {
        tm.insert((i & 63, format!("t_{}", i)), i);
        nm.insert(NominalKey { hi: i / 64, lo: i % 64 }, i.wrapping_mul(7));
    }
    let mut h = FNV_OFFSET;
    for j in 0..n {
        if let Some(&v) = tm.get(&(j & 63, format!("t_{}", j))) {
            h = fnv_mix(h, v as u64);
        }
        if let Some(&v) = nm.get(&NominalKey { hi: j / 64, lo: j % 64 }) {
            h = fnv_mix(h, v as u64);
        }
    }
    h
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let n: i64 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(1024);
    let ops: i64 = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(2048);
    let cow_iters: i64 = args.get(5).and_then(|s| s.parse().ok()).unwrap_or(8);
    let nt_n = if n > 1024 { 1024 } else { n };

    let mut last = 0u64;
    for _ in 0..warmup {
        let h1 = churn_phase(n, ops);
        let h2 = lookup_miss_phase(n, ops);
        let h3 = snapshot_cow_phase(n, cow_iters);
        let h4 = nominal_and_tuple_phase(nt_n);
        last = fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        let h1 = churn_phase(n, ops);
        let t1 = Instant::now();
        let h2 = lookup_miss_phase(n, ops);
        let t2 = Instant::now();
        let h3 = snapshot_cow_phase(n, cow_iters);
        let t3 = Instant::now();
        let h4 = nominal_and_tuple_phase(nt_n);
        let t4 = Instant::now();
        last = fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4);
        println!("PHASE_MS=churn={:.6}", (t1 - t0).as_secs_f64() * 1e3);
        println!("PHASE_MS=lookup_miss={:.6}", (t2 - t1).as_secs_f64() * 1e3);
        println!("PHASE_MS=snapshot_cow={:.6}", (t3 - t2).as_secs_f64() * 1e3);
        println!("PHASE_MS=nom_tuple={:.6}", (t4 - t3).as_secs_f64() * 1e3);
        println!("RUN_MS={:.6}", (t4 - t0).as_secs_f64() * 1e3);
    }
    println!("CHECKSUM={:016x}", last);
}
