use std::env;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

fn splitmix64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

fn run_once(num_tasks: usize) -> u64 {
    let sock_tasks = (num_tasks / 4).max(1);
    let timer_tasks = num_tasks - sock_tasks;

    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let port = listener.local_addr().expect("local_addr").port();

    let (tx, rx) = mpsc::channel::<u64>();

    let sock_xor = thread::scope(|scope| {
        let srv = scope.spawn(move || {
            let mut handlers = Vec::with_capacity(sock_tasks);
            for _ in 0..sock_tasks {
                let (mut stream, _) = listener.accept().expect("accept");
                let _ = stream.set_nodelay(true);
                handlers.push(thread::spawn(move || {
                    let mut buf = [0u8; 32];
                    for _ in 0..4 {
                        stream.read_exact(&mut buf).expect("srv read");
                        for w in 0..4 {
                            let mut v = u64::from_le_bytes(buf[w * 8..w * 8 + 8].try_into().unwrap());
                            v ^= 0xa5a5a5a5a5a5a5a5;
                            buf[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
                        }
                        stream.write_all(&buf).expect("srv write");
                    }
                }));
            }
            for h in handlers {
                h.join().expect("srv handler join");
            }
        });

        let mut clients = Vec::with_capacity(sock_tasks);
        for cid in 0..sock_tasks {
            clients.push(scope.spawn(move || {
                let mut stream = TcpStream::connect(("127.0.0.1", port)).expect("connect");
                let _ = stream.set_nodelay(true);
                let mut buf = [0u8; 32];
                let mut acc = 0u64;
                for rid in 0..4usize {
                    for w in 0..4usize {
                        let v = splitmix64(((cid as u64) << 12) ^ ((rid as u64) << 4) ^ (w as u64) ^ 0x77);
                        buf[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
                    }
                    stream.write_all(&buf).expect("cli write");
                    stream.read_exact(&mut buf).expect("cli read");
                    for w in 0..4 {
                        acc ^= u64::from_le_bytes(buf[w * 8..w * 8 + 8].try_into().unwrap());
                    }
                }
                acc
            }));
        }

        let mut tworkers = Vec::with_capacity(timer_tasks);
        for tid in 0..timer_tasks {
            let tx_c = tx.clone();
            tworkers.push(scope.spawn(move || {
                if tid % 16 == 0 {
                    thread::sleep(Duration::from_millis(1));
                } else {
                    thread::yield_now();
                }
                tx_c.send(splitmix64((tid as u64).wrapping_mul(131).wrapping_add(0x55)))
                    .expect("send");
            }));
        }

        let mut sx = 0u64;
        for c in clients {
            sx ^= c.join().expect("client join");
        }
        for tw in tworkers {
            tw.join().expect("timer join");
        }
        srv.join().expect("srv join");
        sx
    });

    drop(tx);
    let mut timer_xor = 0u64;
    for _ in 0..timer_tasks {
        timer_xor ^= rx.recv().expect("recv");
    }

    sock_xor ^ timer_xor ^ splitmix64((num_tasks as u64).wrapping_mul(7919).wrapping_add(17))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let arg = |i: usize, d: usize| args.get(i).and_then(|s| s.parse::<usize>().ok()).unwrap_or(d);
    let warmup = arg(1, 1);
    let runs = arg(2, 3);
    let num_tasks = arg(3, 64);

    let mut last = 0u64;
    for _ in 0..warmup {
        last = run_once(num_tasks);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        last = run_once(num_tasks);
        println!("RUN_MS={:.6}", t0.elapsed().as_secs_f64() * 1000.0);
    }
    println!("CHECKSUM={:016x}", last);
}
