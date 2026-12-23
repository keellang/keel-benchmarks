use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::Instant;

#[inline(always)]
fn sm(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

const CAP: usize = 256;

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

    fn reset(&self) {
        let mut g = self.st.lock().unwrap();
        g.head = 0;
        g.tail = 0;
        g.len = 0;
        g.closed = false;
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

struct WaveState {
    gen: u64,
    wave_idx: u64,
    pending: usize,
    stop: bool,
}

struct WavePool {
    st: Mutex<WaveState>,
    start_cv: Condvar,
    done_cv: Condvar,
    wave_atomic: AtomicU64,
    wch: MpmcChan,
}

fn run(m: u64, wp: &WavePool) -> u64 {
    let q = MpmcChan::new();
    let ops = AtomicU64::new(0);
    let done_prods = AtomicU64::new(0);
    let acc = Mutex::new((0u64, 0u64));

    thread::scope(|s| {
        for pid in 0..4u64 {
            let q_ref = &q;
            let done_ref = &done_prods;
            s.spawn(move || {
                let base = pid * 1_000_000;
                for i in 0..m {
                    q_ref.send(sm(base + i));
                }
                if done_ref.fetch_add(1, Ordering::AcqRel) + 1 == 4 {
                    q_ref.close();
                }
            });
        }
        for _ in 0..4 {
            let q_ref = &q;
            let ops_ref = &ops;
            let acc_ref = &acc;
            s.spawn(move || {
                let (mut bx, mut bc) = (0u64, 0u64);
                while let Some(v) = q_ref.recv() {
                    ops_ref.fetch_add(1, Ordering::Relaxed);
                    bx ^= v;
                    bc += 1;
                    if bc == 4 {
                        let mut a = acc_ref.lock().unwrap();
                        a.0 ^= bx;
                        a.1 += 4;
                        bx = 0;
                        bc = 0;
                    }
                }
                if bc > 0 {
                    let mut a = acc_ref.lock().unwrap();
                    a.0 ^= bx;
                    a.1 += bc;
                }
            });
        }
    });

    let (ax, ac) = *acc.lock().unwrap();
    wp.wave_atomic.store(0, Ordering::Relaxed);
    let waves = (m / 250).max(8);
    let mut wx = 0u64;
    for w in 0..waves {
        wp.wch.reset();
        {
            let mut st = wp.st.lock().unwrap();
            st.wave_idx = w;
            st.pending = 4;
            st.gen += 1;
            wp.start_cv.notify_all();
        }
        for _ in 0..4 {
            if let Some(v) = wp.wch.recv() {
                wx ^= v;
            }
        }
        let mut st = wp.st.lock().unwrap();
        while st.pending > 0 {
            st = wp.done_cv.wait(st).unwrap();
        }
    }

    ax ^ wx ^ sm(ops.load(Ordering::Relaxed)) ^ sm(ac * 31 + wp.wave_atomic.load(Ordering::Acquire))
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let w = a.get(1).and_then(|x| x.parse().ok()).unwrap_or(1usize);
    let r = a.get(2).and_then(|x| x.parse().ok()).unwrap_or(3usize);
    let m = a.get(3).and_then(|x| x.parse().ok()).unwrap_or(1000u64);

    let wp = Arc::new(WavePool {
        st: Mutex::new(WaveState {
            gen: 0,
            wave_idx: 0,
            pending: 0,
            stop: false,
        }),
        start_cv: Condvar::new(),
        done_cv: Condvar::new(),
        wave_atomic: AtomicU64::new(0),
        wch: MpmcChan::new(),
    });

    let mut wthreads = Vec::with_capacity(4);
    for tid in 0..4u64 {
        let wp_c = Arc::clone(&wp);
        wthreads.push(thread::spawn(move || {
            let mut seen = 0u64;
            loop {
                let widx = {
                    let mut st = wp_c.st.lock().unwrap();
                    while st.gen == seen && !st.stop {
                        st = wp_c.start_cv.wait(st).unwrap();
                    }
                    if st.stop {
                        return;
                    }
                    seen = st.gen;
                    st.wave_idx
                };
                for _ in 0..16 {
                    wp_c.wave_atomic.fetch_add(1, Ordering::Relaxed);
                }
                wp_c.wch.send(sm(widx * 17 + tid));
                let mut st = wp_c.st.lock().unwrap();
                st.pending -= 1;
                if st.pending == 0 {
                    wp_c.done_cv.notify_one();
                }
            }
        }));
    }

    for _ in 0..w {
        run(m, &wp);
    }
    let mut z = 0u64;
    for _ in 0..r {
        let t = Instant::now();
        z = run(m, &wp);
        println!("RUN_MS={:.6}", t.elapsed().as_secs_f64() * 1000.0);
    }

    {
        let mut st = wp.st.lock().unwrap();
        st.stop = true;
        wp.start_cv.notify_all();
    }
    for th in wthreads {
        th.join().unwrap();
    }
    println!("CHECKSUM={z:016x}");
}
