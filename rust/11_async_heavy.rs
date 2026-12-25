use std::collections::VecDeque;
use std::env;
use std::io::{ErrorKind, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::thread;
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::io::{AsRawSocket, RawSocket};
#[cfg(unix)]
use std::os::fd::{AsRawFd, RawFd};

#[cfg(windows)]
#[repr(C)]
#[derive(Clone, Copy)]
struct PollFd {
    fd: RawSocket,
    events: i16,
    revents: i16,
}

#[cfg(windows)]
const POLL_RD: i16 = 0x0100; // POLLRDNORM
#[cfg(windows)]
const POLL_WR: i16 = 0x0010; // POLLWRNORM

#[cfg(windows)]
#[link(name = "ws2_32")]
extern "system" {
    fn WSAPoll(fdarray: *mut PollFd, fds: u32, timeout: i32) -> i32;
}

#[cfg(unix)]
#[repr(C)]
#[derive(Clone, Copy)]
struct PollFd {
    fd: RawFd,
    events: i16,
    revents: i16,
}

#[cfg(unix)]
const POLL_RD: i16 = 0x0001; // POLLIN
#[cfg(unix)]
const POLL_WR: i16 = 0x0004; // POLLOUT

#[cfg(unix)]
extern "C" {
    fn poll(fds: *mut PollFd, nfds: usize, timeout: i32) -> i32;
}

#[cfg(all(unix, target_pointer_width = "64", any(target_os = "macos", target_os = "linux")))]
fn raise_nofile_limit(min_fds: u64) {
    #[repr(C)]
    struct RLimit {
        rlim_cur: u64,
        rlim_max: u64,
    }
    #[cfg(target_os = "macos")]
    const RLIMIT_NOFILE: i32 = 8;
    #[cfg(target_os = "macos")]
    const RLIM_INFINITY: u64 = 0x7fff_ffff_ffff_ffff;
    #[cfg(target_os = "linux")]
    const RLIMIT_NOFILE: i32 = 7;
    #[cfg(target_os = "linux")]
    const RLIM_INFINITY: u64 = u64::MAX;

    extern "C" {
        fn getrlimit(resource: i32, rlim: *mut RLimit) -> i32;
        fn setrlimit(resource: i32, rlim: *const RLimit) -> i32;
    }

    let mut rl = RLimit { rlim_cur: 0, rlim_max: 0 };
    if unsafe { getrlimit(RLIMIT_NOFILE, &mut rl) } != 0 {
        return;
    }
    let desired = min_fds.max(4096);
    if rl.rlim_cur >= desired {
        return;
    }
    let cap = |t: u64| if rl.rlim_max != RLIM_INFINITY { t.min(rl.rlim_max) } else { t };
    let target = cap(desired);
    if target > rl.rlim_cur {
        let next = RLimit { rlim_cur: target, rlim_max: rl.rlim_max };
        if unsafe { setrlimit(RLIMIT_NOFILE, &next) } != 0 && target > min_fds {
            let fallback = RLimit { rlim_cur: cap(min_fds), rlim_max: rl.rlim_max };
            if fallback.rlim_cur > rl.rlim_cur {
                let _ = unsafe { setrlimit(RLIMIT_NOFILE, &fallback) };
            }
        }
    }
}

#[cfg(not(all(unix, target_pointer_width = "64", any(target_os = "macos", target_os = "linux"))))]
fn raise_nofile_limit(_min_fds: u64) {}

#[inline(always)]
fn splitmix64(x: u64) -> u64 {
    let mut z = x.wrapping_add(0x9e3779b97f4a7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
    z ^ (z >> 31)
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Role {
    Client,
    Server,
}

struct Conn {
    stream: Option<TcpStream>,
    role: Role,
    id: usize,
    round: usize,
    phase: u8, // Client: 1=write, 2=read, 3=done; Server: 0=read, 1=write, 2=done
    off: usize,
    buf: [u8; 32],
    xor_acc: u64,
}

struct TimerTask {
    tid: usize,
    deadline: Instant,
    done: bool,
}

impl Conn {
    fn fill_client_req(&mut self) {
        for w in 0..4usize {
            let v = splitmix64(((self.id as u64) << 12) ^ ((self.round as u64) << 4) ^ (w as u64) ^ 0x77);
            self.buf[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
        }
        self.off = 0;
    }

    fn want_read(&self) -> bool {
        self.stream.is_some()
            && match self.role {
                Role::Client => self.phase == 2,
                Role::Server => self.phase == 0,
            }
    }

    fn want_write(&self) -> bool {
        self.stream.is_some()
            && match self.role {
                Role::Client => self.phase == 1,
                Role::Server => self.phase == 1,
            }
    }

    fn step_client(&mut self, clients_done: &mut usize, sock_xor: &mut u64) {
        loop {
            if self.phase == 1 {
                let s = match self.stream.as_mut() {
                    Some(s) => s,
                    None => return,
                };
                while self.off < 32 {
                    match s.write(&self.buf[self.off..32]) {
                        Ok(n) if n > 0 => self.off += n,
                        Ok(_) => return,
                        Err(e) if e.kind() == ErrorKind::WouldBlock || e.kind() == ErrorKind::Interrupted => return,
                        Err(_) => return,
                    }
                }
                self.phase = 2;
                self.off = 0;
            }
            if self.phase == 2 {
                let s = match self.stream.as_mut() {
                    Some(s) => s,
                    None => return,
                };
                while self.off < 32 {
                    match s.read(&mut self.buf[self.off..32]) {
                        Ok(n) if n > 0 => self.off += n,
                        Ok(_) => return,
                        Err(e) if e.kind() == ErrorKind::WouldBlock || e.kind() == ErrorKind::Interrupted => return,
                        Err(_) => return,
                    }
                }
                for w in 0..4 {
                    let v = u64::from_le_bytes(self.buf[w * 8..w * 8 + 8].try_into().unwrap());
                    self.xor_acc ^= v;
                }
                self.round += 1;
                if self.round >= 4 {
                    *sock_xor ^= self.xor_acc;
                    self.stream = None;
                    self.phase = 3;
                    *clients_done += 1;
                    return;
                }
                self.phase = 1;
                self.fill_client_req();
            } else {
                return;
            }
        }
    }

    fn step_server(&mut self, servers_done: &mut usize) {
        loop {
            if self.phase == 0 {
                let s = match self.stream.as_mut() {
                    Some(s) => s,
                    None => return,
                };
                while self.off < 32 {
                    match s.read(&mut self.buf[self.off..32]) {
                        Ok(n) if n > 0 => self.off += n,
                        Ok(_) => {
                            self.stream = None;
                            self.phase = 2;
                            *servers_done += 1;
                            return;
                        }
                        Err(e) if e.kind() == ErrorKind::WouldBlock || e.kind() == ErrorKind::Interrupted => return,
                        Err(_) => {
                            self.stream = None;
                            self.phase = 2;
                            *servers_done += 1;
                            return;
                        }
                    }
                }
                for w in 0..4 {
                    let mut v = u64::from_le_bytes(self.buf[w * 8..w * 8 + 8].try_into().unwrap());
                    v ^= 0xa5a5a5a5a5a5a5a5;
                    self.buf[w * 8..w * 8 + 8].copy_from_slice(&v.to_le_bytes());
                }
                self.phase = 1;
                self.off = 0;
            }
            if self.phase == 1 {
                let s = match self.stream.as_mut() {
                    Some(s) => s,
                    None => return,
                };
                while self.off < 32 {
                    match s.write(&self.buf[self.off..32]) {
                        Ok(n) if n > 0 => self.off += n,
                        Ok(_) => {
                            self.stream = None;
                            self.phase = 2;
                            *servers_done += 1;
                            return;
                        }
                        Err(e) if e.kind() == ErrorKind::WouldBlock || e.kind() == ErrorKind::Interrupted => return,
                        Err(_) => {
                            self.stream = None;
                            self.phase = 2;
                            *servers_done += 1;
                            return;
                        }
                    }
                }
                self.round += 1;
                if self.round >= 4 {
                    self.stream = None;
                    self.phase = 2;
                    *servers_done += 1;
                    return;
                }
                self.phase = 0;
                self.off = 0;
            } else {
                return;
            }
        }
    }
}

#[inline(always)]
fn raw_fd_of_listener(l: &TcpListener) -> PollFd {
    #[cfg(windows)]
    {
        PollFd { fd: l.as_raw_socket(), events: POLL_RD, revents: 0 }
    }
    #[cfg(unix)]
    {
        PollFd { fd: l.as_raw_fd(), events: POLL_RD, revents: 0 }
    }
}

#[inline(always)]
fn raw_fd_of_stream(s: &TcpStream, events: i16) -> PollFd {
    #[cfg(windows)]
    {
        PollFd { fd: s.as_raw_socket(), events, revents: 0 }
    }
    #[cfg(unix)]
    {
        PollFd { fd: s.as_raw_fd(), events, revents: 0 }
    }
}

fn os_poll(pfds: &mut [PollFd], timeout_ms: i32) -> i32 {
    if pfds.is_empty() {
        if timeout_ms > 0 {
            thread::sleep(Duration::from_millis(timeout_ms as u64));
        }
        return 0;
    }
    unsafe {
        #[cfg(windows)]
        {
            WSAPoll(pfds.as_mut_ptr(), pfds.len() as u32, timeout_ms)
        }
        #[cfg(unix)]
        {
            poll(pfds.as_mut_ptr(), pfds.len(), timeout_ms)
        }
    }
}

fn run_once(num_tasks: usize) -> u64 {
    let sock_tasks = (num_tasks / 4).max(1);
    let timer_tasks = num_tasks - sock_tasks;

    let listener = TcpListener::bind("127.0.0.1:0").expect("bind");
    let addr: SocketAddr = listener.local_addr().expect("local_addr");
    listener.set_nonblocking(true).expect("listener nonblock");

    let mut conns: Vec<Conn> = Vec::with_capacity(sock_tasks * 2);
    let mut accepted = 0usize;

    for cid in 0..sock_tasks {
        let stream = TcpStream::connect(addr).expect("connect");
        let _ = stream.set_nodelay(true);
        stream.set_nonblocking(true).expect("client nonblock");
        let mut c = Conn {
            stream: Some(stream),
            role: Role::Client,
            id: cid,
            round: 0,
            phase: 1,
            off: 0,
            buf: [0u8; 32],
            xor_acc: 0,
        };
        c.fill_client_req();
        conns.push(c);
        while accepted < sock_tasks {
            match listener.accept() {
                Ok((srv, _)) => {
                    let _ = srv.set_nodelay(true);
                    srv.set_nonblocking(true).expect("srv nonblock");
                    conns.push(Conn {
                        stream: Some(srv),
                        role: Role::Server,
                        id: accepted,
                        round: 0,
                        phase: 0,
                        off: 0,
                        buf: [0u8; 32],
                        xor_acc: 0,
                    });
                    accepted += 1;
                }
                Err(e) if e.kind() == ErrorKind::WouldBlock => break,
                Err(e) => panic!("accept: {e}"),
            }
        }
    }

    let start = Instant::now();
    let mut timers: Vec<TimerTask> = (0..timer_tasks)
        .map(|tid| TimerTask {
            tid,
            deadline: if tid % 16 == 0 {
                start + Duration::from_millis(1)
            } else {
                start
            },
            done: false,
        })
        .collect();

    let mut fan_in_chan: VecDeque<u64> = VecDeque::with_capacity(timer_tasks.max(1));
    let mut timer_xor = 0u64;
    let mut timers_fired = 0usize;
    let mut timers_consumed = 0usize;
    let mut clients_done = 0usize;
    let mut servers_done = 0usize;
    let mut sock_xor = 0u64;

    // Initial optimistic non-blocking pass before first poll syscall
    for c in conns.iter_mut() {
        match c.role {
            Role::Client => c.step_client(&mut clients_done, &mut sock_xor),
            Role::Server => c.step_server(&mut servers_done),
        }
    }

    let mut pfds: Vec<PollFd> = Vec::with_capacity(1 + sock_tasks * 2);
    let mut slot_map: Vec<usize> = Vec::with_capacity(1 + sock_tasks * 2);

    while clients_done < sock_tasks || servers_done < sock_tasks || timers_consumed < timer_tasks {
        let now = Instant::now();
        let mut timeout_ms = 5i32;
        if timers_fired < timer_tasks {
            let mut min_rem = Duration::from_secs(60);
            for t in timers.iter_mut() {
                if t.done {
                    continue;
                }
                if now >= t.deadline {
                    t.done = true;
                    timers_fired += 1;
                    fan_in_chan.push_back(splitmix64((t.tid as u64).wrapping_mul(131).wrapping_add(0x55)));
                } else {
                    let rem = t.deadline - now;
                    if rem < min_rem {
                        min_rem = rem;
                    }
                }
            }
            if timers_fired < timer_tasks {
                let ms = ((min_rem.as_nanos() + 999_999) / 1_000_000).max(1) as i32;
                if ms < timeout_ms {
                    timeout_ms = ms;
                }
            }
        }

        // Concurrent fan-in consumer drains ready timer messages each reactor turn
        while let Some(v) = fan_in_chan.pop_front() {
            timer_xor ^= v;
            timers_consumed += 1;
        }

        if clients_done >= sock_tasks && servers_done >= sock_tasks {
            if timers_consumed >= timer_tasks {
                break;
            }
            thread::sleep(Duration::from_millis(timeout_ms as u64));
            continue;
        }

        pfds.clear();
        slot_map.clear();
        if accepted < sock_tasks {
            pfds.push(raw_fd_of_listener(&listener));
            slot_map.push(usize::MAX);
        }
        for (idx, c) in conns.iter().enumerate() {
            let wr = c.want_read();
            let ww = c.want_write();
            if !wr && !ww {
                continue;
            }
            let ev = (if wr { POLL_RD } else { 0 }) | (if ww { POLL_WR } else { 0 });
            if let Some(s) = c.stream.as_ref() {
                pfds.push(raw_fd_of_stream(s, ev));
                slot_map.push(idx);
            }
        }

        let nready = os_poll(&mut pfds, timeout_ms);
        if nready > 0 {
            for i in 0..pfds.len() {
                if pfds[i].revents == 0 {
                    continue;
                }
                let idx = slot_map[i];
                if idx == usize::MAX {
                    while accepted < sock_tasks {
                        match listener.accept() {
                            Ok((srv, _)) => {
                                let _ = srv.set_nodelay(true);
                                srv.set_nonblocking(true).expect("srv nonblock");
                                conns.push(Conn {
                                    stream: Some(srv),
                                    role: Role::Server,
                                    id: accepted,
                                    round: 0,
                                    phase: 0,
                                    off: 0,
                                    buf: [0u8; 32],
                                    xor_acc: 0,
                                });
                                accepted += 1;
                            }
                            Err(e) if e.kind() == ErrorKind::WouldBlock => break,
                            Err(_) => break,
                        }
                    }
                } else {
                    match conns[idx].role {
                        Role::Client => conns[idx].step_client(&mut clients_done, &mut sock_xor),
                        Role::Server => conns[idx].step_server(&mut servers_done),
                    }
                }
            }
        }
    }

    sock_xor ^ timer_xor ^ splitmix64((num_tasks as u64).wrapping_mul(7919).wrapping_add(17))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let arg = |i: usize, d: usize| args.get(i).and_then(|s| s.parse::<usize>().ok()).unwrap_or(d);
    let warmup = arg(1, 1);
    let runs = arg(2, 3);
    let num_tasks = arg(3, 64);
    raise_nofile_limit(((num_tasks / 4).max(1) * 2 + 64) as u64);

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
