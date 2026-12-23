use std::env;
use std::fs;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::thread;
use std::time::Instant;

fn splitmix64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

fn run_once(conns: usize, reqs: usize, num_files: usize) -> u64 {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let port = listener.local_addr().expect("local_addr").port();

    let net_xor = thread::scope(|scope| {
        let srv = scope.spawn(move || {
            let mut handlers = Vec::with_capacity(conns);
            for _ in 0..conns {
                let (mut s, _) = listener.accept().expect("accept");
                let _ = s.set_nodelay(true);
                handlers.push(thread::spawn(move || {
                    let mut buf = [0u8; 128];
                    for _ in 0..reqs {
                        s.read_exact(&mut buf).expect("srv read");
                        for w in 0..16 {
                            let v = u64::from_le_bytes(buf[w * 8..w * 8 + 8].try_into().unwrap())
                                ^ 0x5a5a5a5a5a5a5a5a;
                            buf[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
                        }
                        s.write_all(&buf).expect("srv write");
                    }
                }));
            }
            for h in handlers {
                h.join().expect("srv handler");
            }
        });

        let mut clients = Vec::with_capacity(conns);
        for cid in 0..conns {
            clients.push(scope.spawn(move || {
                let mut s = TcpStream::connect(("127.0.0.1", port)).expect("connect");
                let _ = s.set_nodelay(true);
                let mut buf = [0u8; 128];
                let mut acc = 0u64;
                for rid in 0..reqs {
                    for w in 0..16 {
                        let v = splitmix64(((cid as u64) << 20) ^ ((rid as u64) << 4) ^ (w as u64));
                        buf[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
                    }
                    s.write_all(&buf).expect("cli write");
                    s.read_exact(&mut buf).expect("cli read");
                    for w in 0..16 {
                        acc ^= u64::from_le_bytes(buf[w * 8..w * 8 + 8].try_into().unwrap());
                    }
                }
                acc
            }));
        }

        let mut nx = 0u64;
        for c in clients {
            nx ^= c.join().expect("cli join");
        }
        srv.join().expect("srv join");
        nx
    });

    let dir = format!("keel_bench10_{}", std::process::id());
    fs::create_dir(&dir).expect("create_dir");
    let mut page = [0u8; 4096];
    for f in 0..num_files {
        for w in 0..512 {
            let v = splitmix64(((f as u64) << 16) ^ (w as u64) ^ 0x1234);
            page[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
        }
        fs::write(format!("{dir}/f_{f}.bin"), &page).expect("write");
    }
    let mut fs_xor = 0u64;
    for f in 0..num_files {
        let p = format!("{dir}/f_{f}.bin");
        let raw = fs::read(&p).expect("read");
        for w in 0..512 {
            fs_xor ^= splitmix64(u64::from_le_bytes(raw[w * 8..w * 8 + 8].try_into().unwrap()));
        }
        fs::remove_file(&p).expect("remove_file");
    }
    fs::remove_dir(&dir).expect("remove_dir");

    net_xor
        ^ fs_xor
        ^ splitmix64((conns as u64) * 1000003 + (reqs as u64) * 1009 + (num_files as u64))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let arg = |i: usize, d: usize| args.get(i).and_then(|s| s.parse::<usize>().ok()).unwrap_or(d);
    let (w, r, c, q, f) = (arg(1, 1), arg(2, 3), arg(3, 4), arg(4, 16), arg(5, 16));
    let mut last = 0u64;
    for _ in 0..w {
        last = run_once(c, q, f);
    }
    for _ in 0..r {
        let t0 = Instant::now();
        last = run_once(c, q, f);
        println!("RUN_MS={:.6}", t0.elapsed().as_secs_f64() * 1000.0);
    }
    println!("CHECKSUM={:016x}", last);
}
