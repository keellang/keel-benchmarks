use std::env;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::Instant;

#[inline(always)]
fn mix64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

const CAP: usize = 64;

struct RingState {
    buf: [u64; CAP],
    head: usize,
    tail: usize,
    len: usize,
    closed: bool,
}

struct MpmcChan {
    st: Mutex<RingState>,
    not_empty: Condvar,
    not_full: Condvar,
}

impl MpmcChan {
    fn new() -> Self {
        Self {
            st: Mutex::new(RingState {
                buf: [0; CAP],
                head: 0,
                tail: 0,
                len: 0,
                closed: false,
            }),
            not_empty: Condvar::new(),
            not_full: Condvar::new(),
        }
    }

    fn send(&self, v: u64) {
        let mut g = self.st.lock().unwrap();
        while g.len == CAP {
            g = self.not_full.wait(g).unwrap();
        }
        let t = g.tail;
        g.buf[t] = v;
        g.tail = (t + 1) & (CAP - 1);
        g.len += 1;
        self.not_empty.notify_one();
    }

    fn recv(&self) -> Option<u64> {
        let mut g = self.st.lock().unwrap();
        while g.len == 0 && !g.closed {
            g = self.not_empty.wait(g).unwrap();
        }
        if g.len == 0 {
            return None;
        }
        let h = g.head;
        let v = g.buf[h];
        g.head = (h + 1) & (CAP - 1);
        g.len -= 1;
        self.not_full.notify_one();
        Some(v)
    }

    fn close(&self) {
        let mut g = self.st.lock().unwrap();
        g.closed = true;
        self.not_empty.notify_all();
    }
}

struct CancelGuard<'a>(&'a AtomicU64);
impl<'a> Drop for CancelGuard<'a> {
    fn drop(&mut self) {
        self.0.fetch_add(1, Ordering::Relaxed);
    }
}

struct CancelWaveState {
    gen: usize,
    parked: usize,
    cancelled_gen: usize,
    completed: usize,
    stop: bool,
}

struct CancelPool {
    st: Mutex<CancelWaveState>,
    start_cv: Condvar,
    park_cv: Condvar,
    cancel_cv: Condvar,
    done_cv: Condvar,
    cancelled_total: AtomicU64,
}

fn run_once(msgs_per_prod: u64, cancel_waves: usize, cpool: &CancelPool) -> u64 {
    let ch = MpmcChan::new();
    let mu = Mutex::new(0u64);
    let total_xor = AtomicU64::new(0);
    let done_prods = AtomicU64::new(0);
    cpool.cancelled_total.store(0, Ordering::Relaxed);

    thread::scope(|s| {
        for pid in 0..4u64 {
            let ch_ref = &ch;
            let done_ref = &done_prods;
            s.spawn(move || {
                let base = pid * 1_000_000;
                for i in 0..msgs_per_prod {
                    ch_ref.send(mix64(base + i));
                }
                if done_ref.fetch_add(1, Ordering::AcqRel) + 1 == 4 {
                    ch_ref.close();
                }
            });
        }
        for _ in 0..4 {
            let ch_ref = &ch;
            let mu_ref = &mu;
            let xor_ref = &total_xor;
            s.spawn(move || {
                let mut local_xor = 0u64;
                let mut local_cnt = 0u64;
                while let Some(v) = ch_ref.recv() {
                    local_xor ^= v;
                    local_cnt += 1;
                    if (local_cnt & 15) == 0 {
                        *mu_ref.lock().unwrap() += 16;
                    }
                }
                let rem = local_cnt & 15;
                if rem > 0 {
                    *mu_ref.lock().unwrap() += rem;
                }
                xor_ref.fetch_xor(local_xor, Ordering::AcqRel);
            });
        }
    });

    for _ in 0..cancel_waves {
        let mut st = cpool.st.lock().unwrap();
        st.parked = 0;
        st.completed = 0;
        st.gen += 1;
        let g = st.gen;
        cpool.start_cv.notify_all();
        while st.parked < 2 {
            st = cpool.park_cv.wait(st).unwrap();
        }
        st.cancelled_gen = g;
        cpool.cancel_cv.notify_all();
        while st.completed < 2 {
            st = cpool.done_cv.wait(st).unwrap();
        }
    }

    let total_count = *mu.lock().unwrap();
    let total_cancelled = cpool.cancelled_total.load(Ordering::Acquire);
    total_xor.load(Ordering::Acquire) ^ mix64(total_count) ^ mix64(total_cancelled * 997)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let msgs_per_prod: u64 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(5000);
    let cancel_waves: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(100);

    let cpool = Arc::new(CancelPool {
        st: Mutex::new(CancelWaveState {
            gen: 0,
            parked: 0,
            cancelled_gen: 0,
            completed: 0,
            stop: false,
        }),
        start_cv: Condvar::new(),
        park_cv: Condvar::new(),
        cancel_cv: Condvar::new(),
        done_cv: Condvar::new(),
        cancelled_total: AtomicU64::new(0),
    });

    let mut cworkers = Vec::with_capacity(2);
    for _ in 0..2 {
        let cp = Arc::clone(&cpool);
        cworkers.push(thread::spawn(move || {
            let mut seen = 0usize;
            loop {
                {
                    let mut st = cp.st.lock().unwrap();
                    while st.gen == seen && !st.stop {
                        st = cp.start_cv.wait(st).unwrap();
                    }
                    if st.stop {
                        return;
                    }
                    seen = st.gen;
                    let _guard = CancelGuard(&cp.cancelled_total);
                    st.parked += 1;
                    if st.parked == 2 {
                        cp.park_cv.notify_one();
                    }
                    while st.cancelled_gen != seen {
                        st = cp.cancel_cv.wait(st).unwrap();
                    }
                }
                let mut st = cp.st.lock().unwrap();
                st.completed += 1;
                if st.completed == 2 {
                    cp.done_cv.notify_one();
                }
            }
        }));
    }

    let mut last = 0u64;
    for _ in 0..warmup {
        last = run_once(msgs_per_prod, cancel_waves, &cpool);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        last = run_once(msgs_per_prod, cancel_waves, &cpool);
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }

    {
        let mut st = cpool.st.lock().unwrap();
        st.stop = true;
        cpool.start_cv.notify_all();
    }
    for cw in cworkers {
        cw.join().unwrap();
    }
    println!("CHECKSUM={:016x}", last);
}
