use std::collections::VecDeque;
use std::env;
use std::sync::atomic::{AtomicI64, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::Instant;

#[inline]
fn sm64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

struct Chan<T> {
    st: Mutex<(VecDeque<T>, bool)>,
    cv: Condvar,
}

impl<T> Chan<T> {
    fn new() -> Self {
        Self { st: Mutex::new((VecDeque::new(), false)), cv: Condvar::new() }
    }
    fn send(&self, v: T) {
        let mut g = self.st.lock().unwrap();
        g.0.push_back(v);
        self.cv.notify_one();
    }
    fn recv(&self) -> Option<T> {
        let mut g = self.st.lock().unwrap();
        loop {
            if let Some(v) = g.0.pop_front() {
                return Some(v);
            }
            if g.1 {
                return None;
            }
            g = self.cv.wait(g).unwrap();
        }
    }
    fn close(&self) {
        let mut g = self.st.lock().unwrap();
        g.1 = true;
        self.cv.notify_all();
    }
}

fn pipeline_phase(num_prods: usize, num_cons: usize, total_msgs: i64, window: usize, slow_cons: bool) -> u64 {
    let ch = Arc::new(Chan::<u64>::new());
    let credits = Arc::new(Chan::<u8>::new());
    let done_prods = Arc::new(AtomicI64::new(0));
    let recv_cnt = Arc::new(AtomicI64::new(0));
    let sums = Arc::new(Mutex::new((0u64, 0u64)));

    for _ in 0..window {
        credits.send(1);
    }

    let mut prods = Vec::with_capacity(num_prods);
    for pid in 0..num_prods {
        let ch = Arc::clone(&ch);
        let credits = Arc::clone(&credits);
        let done_prods = Arc::clone(&done_prods);
        prods.push(thread::spawn(move || {
            let mut idx = pid as i64;
            while idx < total_msgs {
                if credits.recv().is_none() {
                    break;
                }
                let v = sm64((idx as u64).wrapping_mul(17).wrapping_add(1));
                ch.send(v);
                idx += num_prods as i64;
            }
            if done_prods.fetch_add(1, Ordering::AcqRel) + 1 == num_prods as i64 {
                ch.close();
            }
        }));
    }

    let mut cons = Vec::with_capacity(num_cons);
    for cid in 0..num_cons {
        let ch = Arc::clone(&ch);
        let credits = Arc::clone(&credits);
        let recv_cnt = Arc::clone(&recv_cnt);
        let sums = Arc::clone(&sums);
        cons.push(thread::spawn(move || {
            let mut lc = 0i64;
            let mut ls = 0u64;
            let mut lsq = 0u64;
            while let Some(v) = ch.recv() {
                let mut w = v;
                if slow_cons && cid == 0 {
                    for _ in 0..16 {
                        w = sm64(w);
                    }
                }
                lc += 1;
                ls = ls.wrapping_add(v);
                lsq = lsq.wrapping_add(v.wrapping_mul(v));
                if (w & 1024) == u64::MAX {
                    panic!("impossible");
                }
                credits.send(1);
            }
            recv_cnt.fetch_add(lc, Ordering::Relaxed);
            let mut g = sums.lock().unwrap();
            g.0 = g.0.wrapping_add(ls);
            g.1 = g.1.wrapping_add(lsq);
        }));
    }

    for p in prods { p.join().unwrap(); }
    for c in cons { c.join().unwrap(); }
    credits.close();

    let got = recv_cnt.load(Ordering::Acquire);
    assert_eq!(got, total_msgs, "message count mismatch");
    let (sum, sq) = *sums.lock().unwrap();
    sm64(got as u64).wrapping_add(sum).wrapping_add(sq.wrapping_mul(3))
}

fn cancel_storm_phase(waves: usize, tpw: usize) -> u64 {
    let defers = Arc::new(AtomicI64::new(0));
    for _ in 0..waves {
        let gate = Arc::new(Chan::<u8>::new());
        let mut ts = Vec::with_capacity(tpw);
        for _ in 0..tpw {
            let gate = Arc::clone(&gate);
            let defers = Arc::clone(&defers);
            ts.push(thread::spawn(move || {
                let _ = gate.recv();
                defers.fetch_add(1, Ordering::Relaxed);
            }));
        }
        gate.close();
        for t in ts { t.join().unwrap(); }
    }
    let got = defers.load(Ordering::Acquire);
    assert_eq!(got, (waves * tpw) as i64);
    sm64((got as u64).wrapping_mul(997).wrapping_add(waves as u64))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let total: i64 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(4096);
    let window: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(64);
    let waves: usize = args.get(5).and_then(|s| s.parse().ok()).unwrap_or(50);

    let mut last = 0u64;
    for _ in 0..warmup {
        let h1 = pipeline_phase(8, 8, total, window, false);
        let h2 = pipeline_phase(8, 8, total / 2, window, true);
        let h3 = cancel_storm_phase(waves, 8);
        last = sm64(h1).wrapping_add(sm64(h2).wrapping_mul(3)).wrapping_add(h3);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        let h1 = pipeline_phase(8, 8, total, window, false);
        let t1 = Instant::now();
        let h2 = pipeline_phase(8, 8, total / 2, window, true);
        let t2 = Instant::now();
        let h3 = cancel_storm_phase(waves, 8);
        let t3 = Instant::now();
        last = sm64(h1).wrapping_add(sm64(h2).wrapping_mul(3)).wrapping_add(h3);
        println!("PHASE_MS=balanced={:.6}", (t1 - t0).as_secs_f64() * 1e3);
        println!("PHASE_MS=slow_cons={:.6}", (t2 - t1).as_secs_f64() * 1e3);
        println!("PHASE_MS=cancel_storm={:.6}", (t3 - t2).as_secs_f64() * 1e3);
        println!("RUN_MS={:.6}", (t3 - t0).as_secs_f64() * 1e3);
    }
    println!("CHECKSUM={:016x}", last);
}
