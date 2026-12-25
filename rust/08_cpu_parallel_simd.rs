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

#[cfg(target_arch = "x86_64")]
#[inline(always)]
fn ck(c: u64, rounds: u64) -> u64 {
    use core::arch::x86_64::*;
    unsafe {
        let a0 = sm(c * 2 + 1);
        let b0 = sm(c * 2 + 2);
        let mut iv = _mm_set_epi64x(b0 as i64, a0 as i64);
        let step = _mm_set_epi64x(0x517cc1b727220a95u64 as i64, 0x9e3779b97f4a7c15u64 as i64);
        let mut fv = _mm_set_pd(1.0 + (c % 13) as f64 * 0.25, 0.5 + (c % 17) as f64 * 0.125);
        let mul = _mm_set_pd(0.9998779296875, 1.0001220703125);
        let add = _mm_set_pd(-0.00390625, 0.0078125);
        for r in 0..rounds {
            iv = _mm_xor_si128(
                _mm_add_epi64(iv, step),
                _mm_set_epi64x((r * 3 + 1) as i64, r as i64),
            );
            fv = _mm_add_pd(_mm_mul_pd(fv, mul), add);
        }
        let mut lanes = [0u64; 2];
        let mut dl = [0.0f64; 2];
        _mm_storeu_si128(lanes.as_mut_ptr() as *mut __m128i, iv);
        _mm_storeu_pd(dl.as_mut_ptr(), fv);
        sm(lanes[0] ^ lanes[1] ^ dl[0].to_bits() ^ dl[1].to_bits() ^ c)
    }
}

#[cfg(target_arch = "aarch64")]
#[inline(always)]
fn ck(c: u64, rounds: u64) -> u64 {
    use core::arch::aarch64::*;
    unsafe {
        let init_i = [sm(c * 2 + 1), sm(c * 2 + 2)];
        let step_i = [0x9e3779b97f4a7c15u64, 0x517cc1b727220a95u64];
        let init_f = [0.5 + (c % 17) as f64 * 0.125, 1.0 + (c % 13) as f64 * 0.25];
        let mul_f = [1.0001220703125f64, 0.9998779296875f64];
        let add_f = [0.0078125f64, -0.00390625f64];
        let mut iv = vld1q_u64(init_i.as_ptr());
        let step = vld1q_u64(step_i.as_ptr());
        let mut fv = vld1q_f64(init_f.as_ptr());
        let mul = vld1q_f64(mul_f.as_ptr());
        let add = vld1q_f64(add_f.as_ptr());
        for r in 0..rounds {
            let mask_i = [r, r * 3 + 1];
            iv = veorq_u64(vaddq_u64(iv, step), vld1q_u64(mask_i.as_ptr()));
            fv = vaddq_f64(vmulq_f64(fv, mul), add);
        }
        let mut lanes = [0u64; 2];
        let mut dl = [0.0f64; 2];
        vst1q_u64(lanes.as_mut_ptr(), iv);
        vst1q_f64(dl.as_mut_ptr(), fv);
        sm(lanes[0] ^ lanes[1] ^ dl[0].to_bits() ^ dl[1].to_bits() ^ c)
    }
}

#[cfg(not(any(target_arch = "x86_64", target_arch = "aarch64")))]
#[inline(always)]
fn ck(c: u64, rounds: u64) -> u64 {
    let (mut a, mut b) = (sm(c * 2 + 1), sm(c * 2 + 2));
    let (mut x, mut y) = (0.5 + (c % 17) as f64 * 0.125, 1.0 + (c % 13) as f64 * 0.25);
    for r in 0..rounds {
        a = a.wrapping_add(0x9e3779b97f4a7c15) ^ r;
        b = b.wrapping_add(0x517cc1b727220a95) ^ (r * 3 + 1);
        x = x * 1.0001220703125 + 0.0078125;
        y = y * 0.9998779296875 - 0.00390625;
    }
    sm(a ^ b ^ x.to_bits() ^ y.to_bits() ^ c)
}

struct PoolState {
    gen: u64,
    n: u64,
    rounds: u64,
    active_workers: usize,
    pending: usize,
    stop: bool,
    out: [u64; 64],
}

struct SharedPool {
    state: Mutex<PoolState>,
    work_cv: Condvar,
    done_cv: Condvar,
    workers: usize,
}

impl SharedPool {
    fn run(&self, n: u64, rounds: u64) -> u64 {
        let aw = self.workers.min(n as usize).max(1);
        if self.workers <= 1 {
            let mut x = 0u64;
            for c in 0..n {
                x ^= ck(c, rounds);
            }
            return x;
        }
        {
            let mut st = self.state.lock().unwrap();
            st.n = n;
            st.rounds = rounds;
            st.active_workers = aw;
            st.pending = self.workers - 1;
            st.gen += 1;
            self.work_cv.notify_all();
        }
        let hi0 = n / aw as u64;
        let mut x0 = 0u64;
        for c in 0..hi0 {
            x0 ^= ck(c, rounds);
        }
        let mut st = self.state.lock().unwrap();
        st.out[0] = x0;
        while st.pending > 0 {
            st = self.done_cv.wait(st).unwrap();
        }
        let mut total = 0u64;
        for k in 0..aw {
            total ^= st.out[k];
        }
        total
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let w = a.get(1).and_then(|x| x.parse().ok()).unwrap_or(1usize);
    let q = a.get(2).and_then(|x| x.parse().ok()).unwrap_or(3usize);
    let n = a.get(3).and_then(|x| x.parse().ok()).unwrap_or(128u64);
    let rounds = a.get(4).and_then(|x| x.parse().ok()).unwrap_or(256u64);

    let workers = thread::available_parallelism()
        .map(|x| x.get())
        .unwrap_or(1)
        .min(n.max(1) as usize)
        .clamp(1, 64);

    let shared = Arc::new(SharedPool {
        state: Mutex::new(PoolState {
            gen: 0,
            n,
            rounds,
            active_workers: workers,
            pending: 0,
            stop: false,
            out: [0u64; 64],
        }),
        work_cv: Condvar::new(),
        done_cv: Condvar::new(),
        workers,
    });

    let mut handles = Vec::with_capacity(workers.saturating_sub(1));
    for k in 1..workers {
        let sp = Arc::clone(&shared);
        handles.push(thread::spawn(move || {
            let mut seen = 0u64;
            loop {
                let (cur_n, cur_rounds, aw) = {
                    let mut st = sp.state.lock().unwrap();
                    while st.gen == seen && !st.stop {
                        st = sp.work_cv.wait(st).unwrap();
                    }
                    if st.stop {
                        return;
                    }
                    seen = st.gen;
                    (st.n, st.rounds, st.active_workers)
                };
                let mut acc = 0u64;
                if k < aw {
                    let lo = cur_n * k as u64 / aw as u64;
                    let hi = cur_n * (k + 1) as u64 / aw as u64;
                    for c in lo..hi {
                        acc ^= ck(c, cur_rounds);
                    }
                }
                let mut st = sp.state.lock().unwrap();
                st.out[k] = acc;
                st.pending -= 1;
                if st.pending == 0 {
                    sp.done_cv.notify_one();
                }
            }
        }));
    }

    let mut z = 0u64;
    for _ in 0..w {
        z = shared.run(n, rounds);
    }
    for _ in 0..q {
        let t = Instant::now();
        z = shared.run(n, rounds);
        println!("RUN_MS={:.6}", t.elapsed().as_secs_f64() * 1000.0);
    }

    {
        let mut st = shared.state.lock().unwrap();
        st.stop = true;
        shared.work_cv.notify_all();
    }
    for h in handles {
        h.join().unwrap();
    }
    println!("CHECKSUM={z:016x}");
}
