use std::env;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{mpsc, Arc, Mutex};
use std::thread;
use std::time::Instant;

#[inline(always)]
fn mix64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

struct CancelGuard<'a>(&'a AtomicU64);
impl<'a> Drop for CancelGuard<'a> {
    fn drop(&mut self) {
        self.0.fetch_add(1, Ordering::SeqCst);
    }
}

fn run_once(msgs_per_prod: u64, cancel_waves: usize) -> u64 {
    let (tx, rx) = mpsc::sync_channel::<u64>(64);
    let rx = Arc::new(Mutex::new(rx));
    let mu = Mutex::new(0u64);
    let cancelled = AtomicU64::new(0);
    let total_xor = AtomicU64::new(0);

    thread::scope(|s| {
        for pid in 0..4u64 {
            let tx_c = tx.clone();
            s.spawn(move || {
                for i in 0..msgs_per_prod {
                    let v = mix64(pid * 1_000_000 + i);
                    tx_c.send(v).unwrap();
                }
            });
        }
        drop(tx);
        for _ in 0..4 {
            let rx_c = Arc::clone(&rx);
            let mu_ref = &mu;
            let xor_ref = &total_xor;
            s.spawn(move || {
                let mut local_xor = 0u64;
                let mut local_cnt = 0u64;
                loop {
                    let item = { rx_c.lock().unwrap().recv() };
                    match item {
                        Ok(v) => {
                            local_xor ^= v;
                            local_cnt += 1;
                            if (local_cnt & 15) == 0 {
                                *mu_ref.lock().unwrap() += 16;
                            }
                        }
                        Err(_) => break,
                    }
                }
                let rem = local_cnt & 15;
                if rem > 0 {
                    *mu_ref.lock().unwrap() += rem;
                }
                xor_ref.fetch_xor(local_xor, Ordering::SeqCst);
            });
        }
    });

    for _ in 0..cancel_waves {
        let (gtx, grx) = mpsc::sync_channel::<u64>(1);
        let grx = Arc::new(Mutex::new(grx));
        thread::scope(|s| {
            for _ in 0..2 {
                let grx_c = Arc::clone(&grx);
                let cref = &cancelled;
                s.spawn(move || {
                    let _guard = CancelGuard(cref);
                    let _ = grx_c.lock().unwrap().recv();
                });
            }
            drop(gtx); // triggers cancellation/unblock of both receivers
        });
    }

    let total_count = *mu.lock().unwrap();
    let total_cancelled = cancelled.load(Ordering::SeqCst);
    total_xor.load(Ordering::SeqCst) ^ mix64(total_count) ^ mix64(total_cancelled * 997)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let msgs_per_prod: u64 = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(5000);
    let cancel_waves: usize = args.get(4).and_then(|s| s.parse().ok()).unwrap_or(100);
    let mut last = 0u64;
    for _ in 0..warmup {
        last = run_once(msgs_per_prod, cancel_waves);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        last = run_once(msgs_per_prod, cancel_waves);
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }
    println!("CHECKSUM={:016x}", last);
}
