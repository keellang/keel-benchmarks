use std::collections::HashSet;
use std::env;
use std::fmt::Write as _;
use std::time::Instant;

enum Json {
    Null,
    Bool(bool),
    Int(i64),
    Str(String),
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>), // preserves insertion order
}

struct Parser<'a> {
    src: &'a [u8],
    pos: usize,
}

impl<'a> Parser<'a> {
    fn skip_ws(&mut self) {
        while self.pos < self.src.len() {
            match self.src[self.pos] {
                b' ' | b'\t' | b'\n' | b'\r' => self.pos += 1,
                _ => break,
            }
        }
    }

    fn parse_str(&mut self) -> String {
        self.pos += 1; // '"'
        let mut out = Vec::new();
        while self.pos < self.src.len() {
            let c = self.src[self.pos];
            if c == b'"' {
                self.pos += 1;
                break;
            }
            if c == b'\\' {
                self.pos += 1;
                let e = self.src[self.pos];
                self.pos += 1;
                match e {
                    b'n' => out.push(b'\n'),
                    b't' => out.push(b'\t'),
                    b'r' => out.push(b'\r'),
                    _ => out.push(e),
                }
            } else {
                out.push(c);
                self.pos += 1;
            }
        }
        String::from_utf8(out).expect("utf8")
    }

    fn parse_int(&mut self) -> i64 {
        let mut neg = false;
        if self.pos < self.src.len() && self.src[self.pos] == b'-' {
            neg = true;
            self.pos += 1;
        }
        let mut n = 0u64;
        while self.pos < self.src.len() {
            let c = self.src[self.pos];
            if c.is_ascii_digit() {
                n = n.wrapping_mul(10).wrapping_add((c - b'0') as u64);
                self.pos += 1;
            } else {
                break;
            }
        }
        if neg { (0u64.wrapping_sub(n)) as i64 } else { n as i64 }
    }

    fn parse_value(&mut self) -> Json {
        self.skip_ws();
        match self.src[self.pos] {
            b'"' => Json::Str(self.parse_str()),
            b'[' => {
                self.pos += 1;
                self.skip_ws();
                if self.pos < self.src.len() && self.src[self.pos] == b']' {
                    self.pos += 1;
                    return Json::Arr(Vec::new());
                }
                let mut items = Vec::new();
                loop {
                    items.push(self.parse_value());
                    self.skip_ws();
                    if self.src[self.pos] == b',' {
                        self.pos += 1;
                    } else {
                        self.pos += 1;
                        break;
                    }
                }
                Json::Arr(items)
            }
            b'{' => {
                self.pos += 1;
                self.skip_ws();
                if self.pos < self.src.len() && self.src[self.pos] == b'}' {
                    self.pos += 1;
                    return Json::Obj(Vec::new());
                }
                let mut fields: Vec<(String, Json)> = Vec::new();
                loop {
                    self.skip_ws();
                    let k = self.parse_str();
                    self.skip_ws();
                    self.pos += 1; // ':'
                    let v = self.parse_value();
                    if let Some(slot) = fields.iter_mut().find(|(ek, _)| ek == &k) {
                        slot.1 = v;
                    } else {
                        fields.push((k, v));
                    }
                    self.skip_ws();
                    if self.src[self.pos] == b',' {
                        self.pos += 1;
                    } else {
                        self.pos += 1;
                        break;
                    }
                }
                Json::Obj(fields)
            }
            b't' => { self.pos += 4; Json::Bool(true) }
            b'f' => { self.pos += 5; Json::Bool(false) }
            b'n' => { self.pos += 4; Json::Null }
            _ => Json::Int(self.parse_int()),
        }
    }
}

fn transform(j: &Json, depth: i64) -> Json {
    match j {
        Json::Null => Json::Null,
        Json::Bool(b) => Json::Bool(!b),
        Json::Int(n) => Json::Int(n.wrapping_mul(3).wrapping_add(depth)),
        Json::Str(s) => Json::Str(s.clone()),
        Json::Arr(items) => Json::Arr(items.iter().map(|v| transform(v, depth + 1)).collect()),
        Json::Obj(fields) => Json::Obj(
            fields.iter().map(|(k, v)| (k.clone(), transform(v, depth + 1))).collect()
        ),
    }
}

fn write_escaped(out: &mut String, s: &str) {
    out.push('"');
    for b in s.bytes() {
        match b {
            b'"' => out.push_str("\\\""),
            b'\\' => out.push_str("\\\\"),
            b'\n' => out.push_str("\\n"),
            _ => out.push(b as char),
        }
    }
    out.push('"');
}

fn write_escaped_bytes(out: &mut Vec<u8>, s: &str) {
    out.push(b'"');
    for &b in s.as_bytes() {
        match b {
            b'"' => out.extend_from_slice(b"\\\""),
            b'\\' => out.extend_from_slice(b"\\\\"),
            b'\n' => out.extend_from_slice(b"\\n"),
            _ => out.push(b),
        }
    }
    out.push(b'"');
}

fn write_json(out: &mut Vec<u8>, j: &Json) {
    match j {
        Json::Null => out.extend_from_slice(b"null"),
        Json::Bool(b) => out.extend_from_slice(if *b { b"true" } else { b"false" }),
        Json::Int(n) => {
            let mut buf = [0u8; 24];
            let mut end = buf.len();
            let negative = *n < 0;
            let mut value = n.unsigned_abs();
            while value >= 10 { end -= 1; buf[end] = b'0' + (value % 10) as u8; value /= 10; }
            end -= 1; buf[end] = b'0' + value as u8;
            if negative { end -= 1; buf[end] = b'-'; }
            out.extend_from_slice(&buf[end..]);
        }
        Json::Str(s) => write_escaped_bytes(out, s),
        Json::Arr(items) => {
            out.push(b'[');
            for (i, v) in items.iter().enumerate() {
                if i > 0 { out.push(b','); }
                write_json(out, v);
            }
            out.push(b']');
        }
        Json::Obj(fields) => {
            out.push(b'{');
            for (i, (k, v)) in fields.iter().enumerate() {
                if i > 0 { out.push(b','); }
                write_escaped_bytes(out, k);
                out.push(b':');
                write_json(out, v);
            }
            out.push(b'}');
        }
    }
}

fn count_runes_and_tags<'a>(j: &'a Json, tags: &mut HashSet<&'a str>) -> u64 {
    match j {
        Json::Null => 1,
        Json::Bool(b) => if *b { 2 } else { 3 },
        Json::Int(n) => (*n & 255) as u64,
        Json::Str(s) => {
            tags.insert(s.as_str());
            s.chars().count() as u64
        }
        Json::Arr(items) => items.iter().fold(0u64, |acc, v| acc.wrapping_add(count_runes_and_tags(v, tags))),
        Json::Obj(fields) => fields.iter().fold(0u64, |acc, (k, v)| {
            acc.wrapping_add(k.chars().count() as u64).wrapping_add(count_runes_and_tags(v, tags))
        }),
    }
}

fn fnv1a(bytes: &[u8]) -> u64 {
    let mut h = 0xcbf29ce484222325u64;
    for &b in bytes {
        h = (h ^ b as u64).wrapping_mul(1099511628211);
    }
    h
}

enum Bounce { Done(u64), More(Box<dyn FnOnce() -> Bounce>) }
fn mutual_a(n: u64, acc: u64) -> Bounce {
    if n == 0 { Bounce::Done(acc) }
    else { Bounce::More(Box::new(move || mutual_b(n - 1, acc.wrapping_add(n.wrapping_mul(7))))) }
}
fn mutual_b(n: u64, acc: u64) -> Bounce {
    if n == 0 { Bounce::Done(acc) }
    else { Bounce::More(Box::new(move || mutual_a(n - 1, acc ^ n.wrapping_mul(13)))) }
}
fn trampoline(mut b: Bounce) -> u64 {
    loop { match b { Bounce::Done(v) => return v, Bounce::More(f) => b = f() } }
}

fn build_fixture(n_items: i32) -> Vec<u8> {
    let _ = write_escaped; // keep unused warning away
    let mut out = String::with_capacity(n_items as usize * 140);
    out.push_str("{\"records\":[");
    for i in 0..n_items {
        if i > 0 { out.push(','); }
        let tag = match i % 4 {
            0 => format!("alpha_雪_{}", i % 16),
            1 => format!("beta_🚀_{}", i % 16),
            2 => format!("gamma_αβ_{}", i % 16),
            _ => format!("delta\\nquote\\\"_{}", i % 16),
        };
        let flag = if i % 2 == 0 { "true" } else { "false" };
        let _ = write!(
            &mut out,
            "{{\"id\":{},\"name\":\"{}\",\"active\":{},\"meta\":{{\"score\":{},\"nil\":null,\"nums\":[{},{},{}]}}}}",
            i, tag, flag, i * 17 - 500, i, i + 1, i * 2
        );
    }
    out.push_str("]}");
    out.into_bytes()
}

fn run_once(src: &[u8], reps: usize, tramp_steps: u64) -> u64 {
    let mut acc = 0u64;
    for _ in 0..reps {
        let mut p = Parser { src, pos: 0 };
        let ast = p.parse_value();
        let ast2 = transform(&ast, 1);
        let mut tags = HashSet::new();
        let rcount = count_runes_and_tags(&ast2, &mut tags);
        let mut ser = Vec::with_capacity(src.len());
        write_json(&mut ser, &ast2);
        let h = fnv1a(&ser);
        acc = acc.wrapping_mul(31).wrapping_add(h).wrapping_add(rcount).wrapping_add(tags.len() as u64);
    }
    acc ^ trampoline(mutual_a(tramp_steps, 17))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let warmup: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(1);
    let runs: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(3);
    let reps: usize = args.get(3).and_then(|s| s.parse().ok()).unwrap_or(10);
    let src = build_fixture(250);
    let tramp_steps = 10_000u64;
    let mut last = 0u64;
    for _ in 0..warmup {
        last = run_once(&src, reps, tramp_steps);
    }
    for _ in 0..runs {
        let t0 = Instant::now();
        last = run_once(&src, reps, tramp_steps);
        let ms = t0.elapsed().as_secs_f64() * 1000.0;
        println!("RUN_MS={:.6}", ms);
    }
    println!("CHECKSUM={:016x}", last);
}
