import { performance } from "node:perf_hooks";
import net from "node:net";
import fsp from "node:fs/promises";
import path from "node:path";

const MASK64 = 0xffffffffffffffffn;
const IV = [
  0x6a09e667f3bcc908n, 0xbb67ae8584caa73bn,
  0x3c6ef372fe94f82bn, 0xa54ff53a5f1d36f1n,
  0x510e527fade682d1n, 0x9b05688c2b3e6c1fn,
  0x1f83d9abfb41bd6bn, 0x5be0cd19137e2179n,
];
const SIGMA = [
  [ 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15],
  [14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3],
  [11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4],
  [ 7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8],
  [ 9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13],
  [ 2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9],
  [12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11],
  [13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10],
  [ 6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5],
  [10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0],
];

// Idiomatic fast JS 64-bit via lo/hi 32-bit pairs for BLAKE2b (BigInt is 20x slower in V8!)
const IV_L = new Uint32Array(8), IV_H = new Uint32Array(8);
for (let i = 0; i < 8; i++) {
  IV_L[i] = Number(IV[i] & 0xffffffffn);
  IV_H[i] = Number((IV[i] >> 32n) & 0xffffffffn);
}

function blake2bXorFirst(data, salt) {
  const hL = new Uint32Array(IV_L), hH = new Uint32Array(IV_H);
  hL[0] ^= 0x01010020;
  const dv = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const mL = new Uint32Array(16), mH = new Uint32Array(16);
  const vL = new Uint32Array(16), vH = new Uint32Array(16);
  const total = data.length;
  let offset = 0;
  while (true) {
    const last = (total - offset) <= 128;
    const endPos = last ? total : offset + 128;
    if (endPos - offset === 128) {
      for (let i = 0; i < 16; i++) {
        mL[i] = dv.getUint32(offset + i * 8, true);
        mH[i] = dv.getUint32(offset + i * 8 + 4, true);
      }
    } else {
      const blk = new Uint8Array(128);
      blk.set(data.subarray(offset, endPos));
      const bdv = new DataView(blk.buffer);
      for (let i = 0; i < 16; i++) {
        mL[i] = bdv.getUint32(i * 8, true);
        mH[i] = bdv.getUint32(i * 8 + 4, true);
      }
    }
    if (offset === 0) mL[0] ^= (salt & 255);
    for (let i = 0; i < 8; i++) { vL[i] = hL[i]; vH[i] = hH[i]; vL[i + 8] = IV_L[i]; vH[i + 8] = IV_H[i]; }
    vL[12] ^= endPos >>> 0;
    vH[12] ^= Math.floor(endPos / 4294967296) >>> 0;
    if (last) { vL[14] ^= 0xffffffff; vH[14] ^= 0xffffffff; }

    for (let r = 0; r < 12; r++) {
      const s = SIGMA[r % 10];
      const G = (a, b, c, d, xi, yi) => {
        // v[a] += v[b] + m[xi]
        let al = vL[a] + vL[b] + mL[xi];
        let ah = (vH[a] + vH[b] + mH[xi] + Math.floor(al / 4294967296)) >>> 0;
        al >>>= 0; vL[a] = al; vH[a] = ah;
        // d = rotr(d ^ a, 32)
        let xl = (vL[d] ^ al) >>> 0, xh = (vH[d] ^ ah) >>> 0;
        vL[d] = xh; vH[d] = xl;
        // c += d
        let cl = vL[c] + vL[d];
        let ch = (vH[c] + vH[d] + Math.floor(cl / 4294967296)) >>> 0;
        cl >>>= 0; vL[c] = cl; vH[c] = ch;
        // b = rotr(b ^ c, 24)
        xl = (vL[b] ^ cl) >>> 0; xh = (vH[b] ^ ch) >>> 0;
        vL[b] = ((xl >>> 24) | (xh << 8)) >>> 0;
        vH[b] = ((xh >>> 24) | (xl << 8)) >>> 0;
        // a += b + m[yi]
        al = vL[a] + vL[b] + mL[yi];
        ah = (vH[a] + vH[b] + mH[yi] + Math.floor(al / 4294967296)) >>> 0;
        al >>>= 0; vL[a] = al; vH[a] = ah;
        // d = rotr(d ^ a, 16)
        xl = (vL[d] ^ al) >>> 0; xh = (vH[d] ^ ah) >>> 0;
        vL[d] = ((xl >>> 16) | (xh << 16)) >>> 0;
        vH[d] = ((xh >>> 16) | (xl << 16)) >>> 0;
        // c += d
        cl = vL[c] + vL[d];
        ch = (vH[c] + vH[d] + Math.floor(cl / 4294967296)) >>> 0;
        cl >>>= 0; vL[c] = cl; vH[c] = ch;
        // b = rotr(b ^ c, 63) == rotl 1
        xl = (vL[b] ^ cl) >>> 0; xh = (vH[b] ^ ch) >>> 0;
        vL[b] = ((xl << 1) | (xh >>> 31)) >>> 0;
        vH[b] = ((xh << 1) | (xl >>> 31)) >>> 0;
      };
      G(0, 4, 8, 12, s[0], s[1]);
      G(1, 5, 9, 13, s[2], s[3]);
      G(2, 6, 10, 14, s[4], s[5]);
      G(3, 7, 11, 15, s[6], s[7]);
      G(0, 5, 10, 15, s[8], s[9]);
      G(1, 6, 11, 12, s[10], s[11]);
      G(2, 7, 8, 13, s[12], s[13]);
      G(3, 4, 9, 14, s[14], s[15]);
    }
    for (let i = 0; i < 8; i++) {
      hL[i] = (hL[i] ^ vL[i] ^ vL[i + 8]) >>> 0;
      hH[i] = (hH[i] ^ vH[i] ^ vH[i + 8]) >>> 0;
    }
    if (last) break;
    offset += 128;
  }
  const rL = (hL[0] ^ hL[1] ^ hL[2] ^ hL[3]) >>> 0;
  const rH = (hH[0] ^ hH[1] ^ hH[2] ^ hH[3]) >>> 0;
  return (BigInt(rH) << 32n) | BigInt(rL);
}

function makeBuffer(size) {
  const buf = new Uint8Array(size);
  const dv = new DataView(buf.buffer);
  let state = 0x123456789abcdef0n;
  for (let i = 0; i < size; i += 8) {
    state = (state + 0x9e3779b97f4a7c15n) & MASK64;
    let z = state;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    z = (z ^ (z >> 31n)) & MASK64;
    dv.setBigUint64(i, z, true);
  }
  return buf;
}

function scalarKernel(rounds) {
  let acc = 0x8000000000000000n;
  let f = -0.0;
  for (let i = 0; i < rounds; i++) {
    const sh = BigInt(i & 63);
    acc = (acc * 6364136223846793005n + 1442695040888963407n) & MASK64;
    acc = (acc ^ (acc >> sh) ^ ((acc << (63n - sh)) & MASK64)) & MASK64;
    const x = ((i & 1023) - 512) * 0.0009765625;
    f = f * 0.5 + (x * x - 0.125) * 0.25;
  }
  const fi = f > 0.0 ? 1n : (f < 0.0 ? 2n : 3n);
  return acc ^ fi;
}

// Bench 02: GC trees + write barriers
function makeTree(depth, seed) {
  if (depth <= 0) return { l: null, r: null, v: seed };
  return {
    l: makeTree(depth - 1, (seed * 3n + 1n) & MASK64),
    r: makeTree(depth - 1, (seed * 5n + 2n) & MASK64),
    v: (seed ^ BigInt(depth)) & 0xffffn,
  };
}
function checkTree(t) {
  if (t.l === null) return t.v;
  return (checkTree(t.l) - checkTree(t.r) + t.v) & MASK64;
}
function run02(maxDepth, barrierRounds) {
  const stretch = makeTree(maxDepth + 1, 7n);
  let acc = checkTree(stretch);
  const longLived = makeTree(maxDepth, 13n);
  for (let depth = 4; depth <= maxDepth; depth += 2) {
    const iters = 1 << (maxDepth - depth + 4);
    let chk = 0n;
    for (let i = 0; i < iters; i++) chk = (chk + checkTree(makeTree(depth, BigInt(i)))) & MASK64;
    acc = (acc * 31n + chk) & MASK64;
  }
  const numHolders = 2048;
  const holders = Array.from({ length: numHolders }, (_, i) => ({ tree: makeTree(3, BigInt(i)), label: `h_${i}`, rev: 0n }));
  for (let p = 0; p < 16; p++) checkTree(makeTree(11, BigInt(p)));
  for (let r = 0; r < barrierRounds; r++) {
    const pref = `r${r}_k`;
    for (let k = 0; k < 128; k++) {
      const idx = (r * 37 + k * 17) & (numHolders - 1);
      holders[idx].tree = makeTree(4, BigInt(r * 1000 + k));
      holders[idx].label = pref + k;
      holders[idx].rev += 1n;
    }
  }
  let hAcc = checkTree(longLived);
  for (const h of holders) {
    hAcc = (hAcc * 33n + checkTree(h.tree) + BigInt(h.label.length) + h.rev) & MASK64;
  }
  return acc ^ hAcc;
}

// Bench 03: JSON AST UTF-8 (idiomatic JS: native JSON.parse + JSON.stringify + Array.from/codepoints + Set!)
function transformJson(v, depth) {
  if (v === null) return null;
  if (typeof v === "boolean") return !v;
  if (typeof v === "number") return Number(BigInt.asIntN(64, BigInt(v) * 3n + BigInt(depth)));
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return v.map((x) => transformJson(x, depth + 1));
  const out = {};
  for (const [k, val] of Object.entries(v)) out[k] = transformJson(val, depth + 1);
  return out;
}
function runeCount(s) {
  let c = 0;
  for (let i = 0; i < s.length; i++) {
    const code = s.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) i++;
    c++;
  }
  return c;
}
function countRunesAndTags(v, tags) {
  if (v === null) return 1n;
  if (typeof v === "boolean") return v ? 2n : 3n;
  if (typeof v === "number") return BigInt(v) & 255n;
  if (typeof v === "string") { tags.add(v); return BigInt(runeCount(v)); }
  if (Array.isArray(v)) {
    let s = 0n;
    for (const x of v) s = (s + countRunesAndTags(x, tags)) & MASK64;
    return s;
  }
  let s = 0n;
  for (const [k, val] of Object.entries(v)) {
    s = (s + BigInt(runeCount(k)) + countRunesAndTags(val, tags)) & MASK64;
  }
  return s;
}
function fnv1a(buf) {
  let h = 0xcbf29ce484222325n;
  for (let i = 0; i < buf.length; i++) h = ((h ^ BigInt(buf[i])) * 1099511628211n) & MASK64;
  return h;
}
function mutualIter(n, acc) {
  let turn = 0;
  while (n > 0n) {
    if (turn === 0) acc = (acc + n * 7n) & MASK64;
    else acc = (acc ^ (n * 13n)) & MASK64;
    n -= 1n;
    turn ^= 1;
  }
  return acc;
}
function buildFixture(nItems) {
  const parts = ['{"records":['];
  for (let i = 0; i < nItems; i++) {
    if (i > 0) parts.push(",");
    const m = i % 4;
    const tag = m === 0 ? `alpha_雪_${i % 16}` : m === 1 ? `beta_🚀_${i % 16}` : m === 2 ? `gamma_αβ_${i % 16}` : `delta\\nquote\\"_${i % 16}`;
    parts.push(`{"id":${i},"name":"${tag}","active":${i % 2 === 0},"meta":{"score":${i * 17 - 500},"nil":null,"nums":[${i},${i + 1},${i * 2}]}}`);
  }
  parts.push("]}");
  return parts.join("");
}
function run03(src, reps) {
  let acc = 0n;
  for (let i = 0; i < reps; i++) {
    const ast = JSON.parse(src);
    const ast2 = transformJson(ast, 1);
    const tags = new Set();
    const rcount = countRunesAndTags(ast2, tags);
    const ser = Buffer.from(JSON.stringify(ast2), "utf8");
    const h = fnv1a(ser);
    acc = (acc * 31n + h + rcount + BigInt(tags.size)) & MASK64;
  }
  return acc ^ mutualIter(10000n, 17n);
}

const _f64Buf = new ArrayBuffer(8);
const _f64View = new Float64Array(_f64Buf);
const _u64View = new BigUint64Array(_f64Buf);
function f64Bits(v) { _f64View[0] = v; return _u64View[0]; }

function sqrtNr(x) {
  let g = x > 1.0 ? x * 0.5 : 1.0;
  for (let i = 0; i < 12; i++) g = 0.5 * (g + x / g);
  return g;
}

function run05(steps) {
  const SM = 39.47841760435743, DPY = 365.24;
  const x = new Float64Array([0, 4.84143144246472090e+00, 8.34336671824457987e+00, 1.28943695621391310e+01, 1.53796971148509165e+01]);
  const y = new Float64Array([0, -1.16032004402742839e+00, 4.12479856412430479e+00, -1.51111514016986312e+01, -2.59193146099879641e+01]);
  const z = new Float64Array([0, -1.03622044471123109e-01, -4.03523417114321381e-01, -2.23307578892655734e-01, 1.79258772950371181e-01]);
  const vx = new Float64Array([0, 1.66007664274403694e-03 * DPY, -2.76742510726862411e-03 * DPY, 2.96460137564761618e-03 * DPY, 2.68067772490389322e-03 * DPY]);
  const vy = new Float64Array([0, 7.69901118419740425e-03 * DPY, 4.99852801234917238e-03 * DPY, 2.37847173959480950e-03 * DPY, 1.62824170038242295e-03 * DPY]);
  const vz = new Float64Array([0, -6.90460016972063023e-05 * DPY, 2.30417297573763929e-05 * DPY, -2.96589568540237556e-05 * DPY, -9.51592254519715870e-05 * DPY]);
  const m = new Float64Array([SM, 9.54791938424326609e-04 * SM, 2.85885980666130812e-04 * SM, 4.36624404335156298e-05 * SM, 5.15138902046611451e-05 * SM]);
  let px = 0, py = 0, pz = 0;
  for (let i = 0; i < 5; i++) { px += vx[i] * m[i]; py += vy[i] * m[i]; pz += vz[i] * m[i]; }
  vx[0] = -px / SM; vy[0] = -py / SM; vz[0] = -pz / SM;
  const energy = () => {
    let e = 0;
    for (let i = 0; i < 5; i++) {
      e += 0.5 * m[i] * (vx[i] * vx[i] + vy[i] * vy[i] + vz[i] * vz[i]);
      for (let j = i + 1; j < 5; j++) {
        const dx = x[i] - x[j], dy = y[i] - y[j], dz = z[i] - z[j];
        e -= (m[i] * m[j]) / sqrtNr(dx * dx + dy * dy + dz * dz);
      }
    }
    return e;
  };
  const e0 = energy();
  const dt = 0.01;
  for (let s = 0; s < steps; s++) {
    for (let i = 0; i < 5; i++) {
      for (let j = i + 1; j < 5; j++) {
        const dx = x[i] - x[j], dy = y[i] - y[j], dz = z[i] - z[j];
        const dsq = dx * dx + dy * dy + dz * dz;
        const mag = dt / (dsq * sqrtNr(dsq));
        const mj = m[j] * mag, mi = m[i] * mag;
        vx[i] -= dx * mj; vy[i] -= dy * mj; vz[i] -= dz * mj;
        vx[j] += dx * mi; vy[j] += dy * mi; vz[j] += dz * mi;
      }
    }
    for (let k = 0; k < 5; k++) { x[k] += dt * vx[k]; y[k] += dt * vy[k]; z[k] += dt * vz[k]; }
  }
  const e1 = energy();
  return f64Bits(e0) ^ f64Bits(e1) ^ f64Bits(x[1]);
}

function run06(n) {
  const p = new Int32Array(n), q = new Int32Array(n), s = new Int32Array(n);
  for (let i = 0; i < n; i++) p[i] = q[i] = s[i] = i;
  let sign = 1, maxFlips = 0, sum = 0;
  while (true) {
    let q0 = p[0];
    if (q0 !== 0) {
      for (let k = 1; k < n; k++) q[k] = p[k];
      let flips = 1;
      while (true) {
        const qq = q[q0];
        if (qq === 0) { sum += sign * flips; if (flips > maxFlips) maxFlips = flips; break; }
        q[q0] = q0;
        if (q0 >= 3) {
          let lo = 1, hi = q0 - 1;
          while (lo < hi) { const t = q[lo]; q[lo] = q[hi]; q[hi] = t; lo++; hi--; }
        }
        q0 = qq; flips++;
      }
    }
    if (sign === 1) { const t = p[1]; p[1] = p[0]; p[0] = t; sign = -1; }
    else {
      const t = p[1]; p[1] = p[2]; p[2] = t; sign = 1;
      for (let idx = 2; idx < n; idx++) {
        const sx = s[idx];
        if (sx !== 0) { s[idx] = sx - 1; break; }
        if (idx === n - 1) return BigInt(sum >>> 0) | (BigInt(maxFlips >>> 0) << 32n);
        s[idx] = idx;
        const t0 = p[0];
        for (let m = 0; m <= idx; m++) p[m] = p[m + 1];
        p[idx + 1] = t0;
      }
    }
  }
}

function run07() {
  const FNV_OFF = 14695981039346656037n, FNV_P = 1099511628211n;
  const mix = (h, v) => ((h ^ BigInt(v)) * FNV_P) & MASK64;
  const xs64 = (s) => { s = (s ^ (s << 13n)) & MASK64; s ^= s >> 7n; return (s ^ (s << 17n)) & MASK64; };
  // 1. Sieve
  const lim = 200000;
  const comp = new Uint8Array(lim + 1);
  for (let p = 2; p * p <= lim; p++) if (comp[p] === 0) for (let m = p * p; m <= lim; m += p) comp[m] = 1;
  let h1 = FNV_OFF, cnt = 0;
  for (let k = 2; k <= lim; k++) if (comp[k] === 0) { cnt++; h1 = mix(h1, k); }
  h1 = mix(h1, cnt);
  // 2. MergeSort
  const n = 65536;
  const a = new Int32Array(n), b = new Int32Array(n);
  let st = 0x123456789ABCDEFn;
  for (let i = 0; i < n; i++) { st = xs64(st); a[i] = Number(st & 0x7FFFFFFFn); }
  for (let w = 1; w < n; w *= 2) {
    for (let l = 0; l < n; l += w * 2) {
      const mid = Math.min(l + w, n), r = Math.min(l + w * 2, n);
      let p = l, q = mid, d = l;
      while (p < mid && q < r) b[d++] = a[p] <= a[q] ? a[p++] : a[q++];
      while (p < mid) b[d++] = a[p++];
      while (q < r) b[d++] = a[q++];
      a.set(b.subarray(l, r), l);
    }
  }
  let h2 = FNV_OFF;
  for (let j = 0; j < n; j++) {
    if (j > 0 && a[j - 1] > a[j]) throw new Error("sort");
    if ((j & 63) === 0) h2 = mix(h2, a[j]);
  }
  h2 = mix(h2, a[n - 1]);
  // 3. Dijkstra
  const V = 2048, deg = 6;
  const to = new Int32Array(V * deg), wt = new Int32Array(V * deg);
  st = 0x517CC1B727220A95n;
  for (let u = 0; u < V; u++) for (let e = 0; e < deg; e++) {
    st = xs64(st); to[u * deg + e] = Number(st & 0x7FFFFFFFn) % V;
    st = xs64(st); wt[u * deg + e] = (Number(st & 0x7FFFFFFFn) % 997) + 1;
  }
  const INF = 1e12;
  const dist = new Float64Array(V);
  let hk = new Float64Array(1024), hv = new Int32Array(1024), hlen = 0;
  const push = (k, v) => {
    if (hlen === hk.length) {
      const nk = new Float64Array(hk.length * 2), nv = new Int32Array(hv.length * 2);
      nk.set(hk); nv.set(hv); hk = nk; hv = nv;
    }
    let idx = hlen++; hk[idx] = k; hv[idx] = v;
    while (idx > 0) {
      const par = (idx - 1) >> 1;
      if (hk[par] <= hk[idx]) break;
      const tk = hk[par]; hk[par] = hk[idx]; hk[idx] = tk;
      const tv = hv[par]; hv[par] = hv[idx]; hv[idx] = tv;
      idx = par;
    }
  };
  let h3 = FNV_OFF;
  for (let si = 0; si < 4; si++) {
    const src = (si * (V >> 2)) % V;
    dist.fill(INF); dist[src] = 0; hlen = 0; push(0, src);
    while (hlen > 0) {
      const d = hk[0], cur = hv[0];
      const rem = --hlen;
      if (rem > 0) {
        hk[0] = hk[rem]; hv[0] = hv[rem];
        let idx = 0;
        while (true) {
          const l = idx * 2 + 1; if (l >= rem) break;
          const r = l + 1; const best = (r < rem && hk[r] < hk[l]) ? r : l;
          if (hk[idx] <= hk[best]) break;
          const tk = hk[idx]; hk[idx] = hk[best]; hk[best] = tk;
          const tv = hv[idx]; hv[idx] = hv[best]; hv[best] = tv;
          idx = best;
        }
      }
      if (d <= dist[cur]) {
        const base = cur * deg;
        for (let e = 0; e < deg; e++) {
          const nxt = to[base + e], nd = d + wt[base + e];
          if (nd < dist[nxt]) { dist[nxt] = nd; push(nd, nxt); }
        }
      }
    }
    for (let k = 0; k < V; k++) if (dist[k] < INF) h3 = mix(h3, dist[k]);
  }
  return h1 ^ h2 ^ h3;
}

const bench = process.argv[2];
const warmup = parseInt(process.argv[3] ?? "2", 10);
const runs = parseInt(process.argv[4] ?? "3", 10);
let last = 0n;
if (bench === "01") {
  const hashReps = parseInt(process.argv[5] ?? "4", 10);
  const buf = makeBuffer(1048576);
  const runOnce = () => {
    let acc = 0n;
    for (let i = 0; i < hashReps; i++) acc ^= blake2bXorFirst(buf, i);
    return acc ^ scalarKernel(1000000);
  };
  for (let w = 0; w < warmup; w++) last = runOnce();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = runOnce();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "02") {
  const maxDepth = parseInt(process.argv[5] ?? "14", 10);
  const barrierRounds = parseInt(process.argv[6] ?? "120", 10);
  for (let w = 0; w < warmup; w++) last = run02(maxDepth, barrierRounds);
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = run02(maxDepth, barrierRounds);
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "03") {
  const reps = parseInt(process.argv[5] ?? "10", 10);
  const src = buildFixture(250);
  for (let w = 0; w < warmup; w++) last = run03(src, reps);
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = run03(src, reps);
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "04") {
  const msgsPerProd = BigInt(process.argv[5] ?? "5000");
  const cancelWaves = parseInt(process.argv[6] ?? "100", 10);
  const mix64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const run04 = async () => {
    const cap = 64;
    const buf = [];
    let closed = false;
    const waitersRecv = [];
    const waitersSend = [];
    const send = async (v) => {
      while (buf.length >= cap) {
        await new Promise((res) => waitersSend.push(res));
      }
      if (waitersRecv.length > 0) {
        waitersRecv.shift()(v);
      } else {
        buf.push(v);
      }
    };
    const closeCh = () => {
      closed = true;
      while (waitersRecv.length > 0) waitersRecv.shift()(null);
    };
    const recv = async () => {
      if (buf.length > 0) {
        const v = buf.shift();
        if (waitersSend.length > 0) waitersSend.shift()();
        return v;
      }
      if (closed) return null;
      return new Promise((res) => waitersRecv.push(res));
    };
    let locked = false;
    const lockQ = [];
    const lock = async () => {
      if (!locked) { locked = true; return; }
      await new Promise((res) => lockQ.push(res));
    };
    const unlock = () => {
      if (lockQ.length > 0) lockQ.shift()();
      else locked = false;
    };
    let totalCount = 0n;
    let totalXor = 0n;
    let doneProds = 0;
    let cancelled = 0n;
    const prods = [];
    const cons = [];
    for (let pid = 0; pid < 4; pid++) {
      const base = BigInt(pid) * 1000000n;
      prods.push((async () => {
        for (let i = 0n; i < msgsPerProd; i++) {
          await send(mix64(base + i));
        }
        doneProds++;
        if (doneProds === 4) closeCh();
      })());
      cons.push((async () => {
        let lx = 0n;
        let lc = 0n;
        while (true) {
          const v = await recv();
          if (v === null) break;
          lx ^= v;
          lc++;
          if ((lc & 15n) === 0n) {
            await lock();
            totalCount += 16n;
            unlock();
          }
        }
        const rem = lc & 15n;
        if (rem > 0n) {
          await lock();
          totalCount += rem;
          unlock();
        }
        totalXor ^= lx;
      })());
    }
    await Promise.all([...prods, ...cons]);
    for (let w = 0; w < cancelWaves; w++) {
      const ac = new AbortController();
      const waiter = (signal) => new Promise((res) => {
        const onAbort = () => { cancelled++; res(); };
        if (signal.aborted) { onAbort(); return; }
        signal.addEventListener("abort", onAbort, { once: true });
      });
      const p1 = waiter(ac.signal);
      const p2 = waiter(ac.signal);
      ac.abort();
      await Promise.all([p1, p2]);
    }
    return (totalXor ^ mix64(totalCount) ^ mix64(cancelled * 997n)) & MASK64;
  };
  for (let w = 0; w < warmup; w++) last = await run04();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = await run04();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "05") {
  const steps = parseInt(process.argv[5] ?? "100000", 10);
  for (let w = 0; w < warmup; w++) last = run05(steps);
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = run05(steps);
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "06") {
  const n = parseInt(process.argv[5] ?? "9", 10);
  for (let w = 0; w < warmup; w++) last = run06(n);
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = run06(n);
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "07") {
  for (let w = 0; w < warmup; w++) last = run07();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = run07();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "08") {
  const chunks = parseInt(process.argv[5] ?? "128", 10);
  const rounds = parseInt(process.argv[6] ?? "256", 10);
  const f64View = new Float64Array(2);
  const u64View = new BigUint64Array(f64View.buffer);
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const run08 = () => {
    let acc = 0n;
    const s0 = 0x9e3779b97f4a7c15n, s1 = 0x517cc1b727220a95n;
    const m0 = 1.0001220703125, m1 = 0.9998779296875;
    const a0 = 0.0078125, a1 = -0.00390625;
    for (let c = 0; c < chunks; c++) {
      const cu = BigInt(c);
      let i0 = sm64(cu * 2n + 1n);
      let i1 = sm64(cu * 2n + 2n);
      let f0 = 0.5 + (c % 17) * 0.125;
      let f1 = 1.0 + (c % 13) * 0.25;
      for (let r = 0; r < rounds; r++) {
        const ru = BigInt(r);
        i0 = ((i0 + s0) & MASK64) ^ ru;
        i1 = ((i1 + s1) & MASK64) ^ (ru * 3n + 1n);
        f0 = f0 * m0 + a0;
        f1 = f1 * m1 + a1;
      }
      f64View[0] = f0;
      f64View[1] = f1;
      acc ^= sm64((i0 ^ i1 ^ u64View[0] ^ u64View[1] ^ cu) & MASK64);
    }
    return acc & MASK64;
  };
  for (let w = 0; w < warmup; w++) last = run08();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = run08();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "09") {
  const msgsPerProd = parseInt(process.argv[5] ?? "1000", 10);
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const makeChannel = (cap) => {
    const q = [];
    const sendW = [];
    const recvW = [];
    let closed = false;
    return {
      async send(v) {
        if (recvW.length > 0) {
          recvW.shift()({ done: false, value: v });
          return;
        }
        while (q.length >= cap) {
          await new Promise((res) => sendW.push(res));
        }
        if (recvW.length > 0) {
          recvW.shift()({ done: false, value: v });
        } else {
          q.push(v);
        }
      },
      async recv() {
        if (q.length > 0) {
          const v = q.shift();
          if (sendW.length > 0) sendW.shift()();
          return { done: false, value: v };
        }
        if (closed) return { done: true, value: 0n };
        return await new Promise((res) => recvW.push(res));
      },
      close() {
        closed = true;
        while (recvW.length > 0) recvW.shift()({ done: true, value: 0n });
      },
    };
  };
  const run09 = async () => {
    const ch = makeChannel(256);
    let doneProds = 0;
    let totalOps = 0n;
    let accXor = 0n;
    let accCnt = 0n;
    const prods = [];
    for (let pid = 0; pid < 4; pid++) {
      prods.push((async () => {
        const base = BigInt(pid) * 1000000n;
        for (let i = 0; i < msgsPerProd; i++) {
          await ch.send(sm64(base + BigInt(i)));
        }
        if (++doneProds === 4) ch.close();
      })());
    }
    const cons = [];
    for (let c = 0; c < 4; c++) {
      cons.push((async () => {
        let bx = 0n, bc = 0n;
        while (true) {
          const item = await ch.recv();
          if (item.done) break;
          totalOps++;
          bx ^= item.value;
          bc++;
          if (bc === 4n) {
            accXor ^= bx;
            accCnt += 4n;
            bx = 0n;
            bc = 0n;
          }
        }
        if (bc > 0n) {
          accXor ^= bx;
          accCnt += bc;
        }
      })());
    }
    await Promise.all([...prods, ...cons]);
    const waves = Math.max(8, Math.floor(msgsPerProd / 250));
    let waveAtomic = 0n;
    let waveXor = 0n;
    for (let w = 0; w < waves; w++) {
      const wch = makeChannel(4);
      const wt = [];
      for (let t = 0; t < 4; t++) {
        wt.push((async () => {
          for (let k = 0; k < 16; k++) waveAtomic++;
          await wch.send(sm64(BigInt(w) * 17n + BigInt(t)));
        })());
      }
      await Promise.all(wt);
      wch.close();
      for (let t = 0; t < 4; t++) {
        const r = await wch.recv();
        waveXor ^= r.value;
      }
    }
    return (accXor ^ waveXor ^ sm64(totalOps) ^ sm64(accCnt * 31n + waveAtomic)) & MASK64;
  };
  for (let w = 0; w < warmup; w++) last = await run09();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = await run09();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "10") {
  const conns = parseInt(process.argv[5] ?? "4", 10);
  const reqs = parseInt(process.argv[6] ?? "16", 10);
  const numFiles = parseInt(process.argv[7] ?? "16", 10);
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const makeReader = (sock) => {
    let chunks = [];
    let avail = 0;
    let waiter = null;
    sock.on("data", (d) => {
      chunks.push(d);
      avail += d.length;
      if (waiter && avail >= waiter.need) {
        const w = waiter;
        waiter = null;
        w.resolve();
      }
    });
    const take = (need) => {
      const merged = chunks.length === 1 ? chunks[0] : Buffer.concat(chunks, avail);
      const out = merged.subarray(0, need);
      const rest = merged.subarray(need);
      chunks = rest.length > 0 ? [rest] : [];
      avail = rest.length;
      return out;
    };
    return async (need) => {
      if (avail >= need) return take(need);
      await new Promise((resolve) => { waiter = { need, resolve }; });
      return take(need);
    };
  };
  const run10 = async () => {
    const serverDone = [];
    const srv = net.createServer((sock) => {
      sock.setNoDelay(true);
      const readExact = makeReader(sock);
      serverDone.push((async () => {
        for (let r = 0; r < reqs; r++) {
          const req = await readExact(128);
          const rep = Buffer.allocUnsafe(128);
          for (let w = 0; w < 16; w++) {
            rep.writeBigUInt64LE((req.readBigUInt64LE(w * 8) ^ 0x5a5a5a5a5a5a5a5an) & MASK64, w * 8);
          }
          await new Promise((res, rej) => sock.write(rep, (e) => e ? rej(e) : res()));
        }
        sock.end();
      })());
    });
    await new Promise((res) => srv.listen(0, "127.0.0.1", res));
    const { port } = srv.address();
    const cliPromises = [];
    for (let cid = 0; cid < conns; cid++) {
      cliPromises.push((async () => {
        const sock = net.connect(port, "127.0.0.1");
        sock.setNoDelay(true);
        const readExact = makeReader(sock);
        await new Promise((res, rej) => { sock.once("connect", res); sock.once("error", rej); });
        let acc = 0n;
        const buf = Buffer.allocUnsafe(128);
        for (let r = 0; r < reqs; r++) {
          for (let w = 0; w < 16; w++) {
            buf.writeBigUInt64LE(sm64((BigInt(cid) << 20n) ^ (BigInt(r) << 4n) ^ BigInt(w)), w * 8);
          }
          await new Promise((res, rej) => sock.write(buf, (e) => e ? rej(e) : res()));
          const rep = await readExact(128);
          for (let w = 0; w < 16; w++) acc ^= rep.readBigUInt64LE(w * 8);
        }
        sock.end();
        return acc;
      })());
    }
    const xors = await Promise.all(cliPromises);
    await Promise.all(serverDone);
    await new Promise((res) => srv.close(res));
    let netXor = 0n;
    for (const x of xors) netXor ^= x;

    const dir = `keel_bench10_${process.pid}`;
    await fsp.mkdir(dir, { recursive: true });
    const page = Buffer.allocUnsafe(4096);
    for (let f = 0; f < numFiles; f++) {
      for (let w = 0; w < 512; w++) {
        page.writeBigUInt64LE(sm64((BigInt(f) << 16n) ^ BigInt(w) ^ 0x1234n), w * 8);
      }
      await fsp.writeFile(path.join(dir, `f_${f}.bin`), page);
    }
    let fsXor = 0n;
    for (let f = 0; f < numFiles; f++) {
      const fp = path.join(dir, `f_${f}.bin`);
      const raw = await fsp.readFile(fp);
      for (let w = 0; w < 512; w++) fsXor ^= sm64(raw.readBigUInt64LE(w * 8));
      await fsp.unlink(fp);
    }
    await fsp.rmdir(dir);
    return (netXor ^ fsXor ^ sm64(BigInt(conns) * 1000003n + BigInt(reqs) * 1009n + BigInt(numFiles))) & MASK64;
  };
  for (let w = 0; w < warmup; w++) last = await run10();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = await run10();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "11") {
  const numTasks = parseInt(process.argv[5] ?? "64", 10);
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const makeReader = (sock) => {
    let chunks = [];
    let avail = 0;
    let waiter = null;
    sock.on("data", (d) => {
      chunks.push(d);
      avail += d.length;
      if (waiter && avail >= waiter.need) {
        const w = waiter;
        waiter = null;
        w.resolve();
      }
    });
    const take = (need) => {
      const merged = chunks.length === 1 ? chunks[0] : Buffer.concat(chunks, avail);
      const out = merged.subarray(0, need);
      const rest = merged.subarray(need);
      chunks = rest.length > 0 ? [rest] : [];
      avail = rest.length;
      return out;
    };
    return async (need) => {
      if (avail >= need) return take(need);
      await new Promise((resolve) => { waiter = { need, resolve }; });
      return take(need);
    };
  };
  const run11 = async () => {
    const sockTasks = Math.max(1, Math.floor(numTasks / 4));
    const timerTasks = numTasks - sockTasks;
    const serverDone = [];
    const srv = net.createServer((sock) => {
      sock.setNoDelay(true);
      const readExact = makeReader(sock);
      serverDone.push((async () => {
        for (let r = 0; r < 4; r++) {
          const req = await readExact(32);
          const rep = Buffer.allocUnsafe(32);
          for (let w = 0; w < 4; w++) {
            rep.writeBigUInt64LE((req.readBigUInt64LE(w * 8) ^ 0xa5a5a5a5a5a5a5a5n) & MASK64, w * 8);
          }
          await new Promise((res, rej) => sock.write(rep, (e) => e ? rej(e) : res()));
        }
        sock.end();
      })());
    });
    await new Promise((res) => srv.listen(0, "127.0.0.1", res));
    const { port } = srv.address();

    const cliPromises = [];
    for (let cid = 0; cid < sockTasks; cid++) {
      cliPromises.push((async () => {
        const sock = net.connect(port, "127.0.0.1");
        sock.setNoDelay(true);
        const readExact = makeReader(sock);
        await new Promise((res, rej) => { sock.once("connect", res); sock.once("error", rej); });
        let acc = 0n;
        const buf = Buffer.allocUnsafe(32);
        for (let r = 0; r < 4; r++) {
          for (let w = 0; w < 4; w++) {
            buf.writeBigUInt64LE(sm64((BigInt(cid) << 12n) ^ (BigInt(r) << 4n) ^ BigInt(w) ^ 0x77n), w * 8);
          }
          await new Promise((res, rej) => sock.write(buf, (e) => e ? rej(e) : res()));
          const rep = await readExact(32);
          for (let w = 0; w < 4; w++) acc ^= rep.readBigUInt64LE(w * 8);
        }
        sock.end();
        return acc;
      })());
    }

    const timerPromises = [];
    for (let tid = 0; tid < timerTasks; tid++) {
      timerPromises.push((async () => {
        if (tid % 16 === 0) {
          await new Promise((res) => setTimeout(res, 1));
        } else {
          await new Promise((res) => setImmediate(res));
        }
        return sm64(BigInt(tid) * 131n + 0x55n);
      })());
    }

    const [sxArr, txArr] = await Promise.all([Promise.all(cliPromises), Promise.all(timerPromises)]);
    await Promise.all(serverDone);
    await new Promise((res) => srv.close(res));
    let sockXor = 0n, timerXor = 0n;
    for (const v of sxArr) sockXor ^= v;
    for (const v of txArr) timerXor ^= v;
    return (sockXor ^ timerXor ^ sm64(BigInt(numTasks) * 7919n + 17n)) & MASK64;
  };
  for (let w = 0; w < warmup; w++) last = await run11();
  for (let r = 0; r < runs; r++) {
    const t0 = performance.now();
    last = await run11();
    console.log(`RUN_MS=${(performance.now() - t0).toFixed(6)}`);
  }
} else if (bench === "12") {
  const rounds = parseInt(process.argv[5] ?? "12", 10);
  const items = parseInt(process.argv[6] ?? "256", 10);
  const blobBytes = parseInt(process.argv[7] ?? "65536", 10);
  const remLen = parseInt(process.argv[8] ?? "16384", 10);
  const majorWaves = parseInt(process.argv[9] ?? "4", 10);
  const waveBlobs = parseInt(process.argv[10] ?? "128", 10);
  const waveBlobBytes = parseInt(process.argv[11] ?? "131072", 10);
  const FNV_OFF = 0xcbf29ce484222325n, FNV_PR = 1099511628211n;
  const fm = (h, v) => ((h ^ v) * FNV_PR) & MASK64;
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  // Fast exact 64-bit splitmix64 using 32-bit limbs (avoids BigInt boxing per 8B blob word in V8).
  const mul64 = (ah, al, bh, bl) => {
    const a00 = al & 0xffff, a16 = al >>> 16;
    const b00 = bl & 0xffff, b16 = bl >>> 16;
    let c00 = a00 * b00;
    let c16 = (c00 >>> 16) + a16 * b00;
    let c32 = c16 >>> 16;
    c16 = (c16 & 0xffff) + a00 * b16;
    c32 += c16 >>> 16;
    const lo = ((c16 & 0xffff) << 16) | (c00 & 0xffff);
    const hi = (c32 + Math.imul(a16, b16) + Math.imul(ah, bl) + Math.imul(al, bh)) >>> 0;
    return [hi, lo >>> 0];
  };
  const add64 = (ah, al, bh, bl) => {
    const lo = (al + bl) >>> 0;
    const carry = lo < (al >>> 0) ? 1 : 0;
    return [(ah + bh + carry) >>> 0, lo];
  };
  const sm64Pairs = (xh, xl) => {
    let [zh, zl] = add64(xh, xl, 0x9e3779b9, 0x7f4a7c15);
    let xh1 = zh ^ (zh >>> 30), xl1 = zl ^ ((zl >>> 30) | (zh << 2));
    [zh, zl] = mul64(xh1 >>> 0, xl1 >>> 0, 0xbf58476d, 0x1ce4e5b9);
    xh1 = zh ^ (zh >>> 27); xl1 = zl ^ ((zl >>> 27) | (zh << 5));
    [zh, zl] = mul64(xh1 >>> 0, xl1 >>> 0, 0x94d049bb, 0x133111eb);
    return [(zh ^ (zh >>> 31)) >>> 0, (zl ^ ((zl >>> 31) | (zh << 1))) >>> 0];
  };
  const makeBlob = (seed, sz) => {
    const nw = Math.floor(sz / 8);
    const buf = new Uint8Array(nw * 8);
    const u32 = new Uint32Array(buf.buffer);
    const sh = Number((seed >> 32n) & 0xffffffffn) >>> 0;
    const sl = Number(seed & 0xffffffffn) >>> 0;
    const [bh, bl] = mul64(sh, sl, 0, 131);
    let ah = bh, al = bl;
    for (let i = 0; i < nw; i++) {
      const [oh, ol] = sm64Pairs(ah, al);
      u32[i * 2] = ol;
      u32[i * 2 + 1] = oh;
      al = (al + 1) >>> 0;
      if (al === 0) ah = (ah + 1) >>> 0;
    }
    return buf;
  };
  const makeChain = (seed, depth, bsz) => {
    let cur = { tag: seed & 0xFFFFn, a: seed & MASK64, b: (seed * 3n) & MASK64, payload: makeBlob(seed, bsz), next: null };
    for (let d = 1; d < depth; d++) {
      const s = (seed + BigInt(d) * 17n) & MASK64;
      cur = { tag: s & 0xFFFFn, a: s, b: BigInt(d), payload: makeBlob(s, 64), next: cur };
    }
    return cur;
  };
  const hashNode = (n) => {
    let h = FNV_OFF;
    for (let c = n; c !== null; c = c.next) {
      h = fm(h, c.tag); h = fm(h, c.a); h = fm(h, BigInt(c.payload.length));
      if (c.payload.length > 0) { h = fm(h, BigInt(c.payload[0])); h = fm(h, BigInt(c.payload[c.payload.length - 1])); }
    }
    return h;
  };
  const survival = (pct) => {
    const ringCap = 256, empty = { tag: 0n, a: 0n, b: 0n, payload: new Uint8Array(0), next: null };
    const ring = new Array(ringCap).fill(empty);
    let keep = 0n, h = FNV_OFF;
    for (let r = 0; r < rounds; r++) {
      for (let i = 0; i < items; i++) {
        const seed = (BigInt(r) * 100003n + BigInt(i) * 37n + BigInt(pct)) & MASK64;
        const bsz = (i & 31) === 0 ? blobBytes : 128;
        const node = makeChain(seed, 4, bsz);
        if (((i * 29 + r * 13) % 100) < pct) { ring[Number(keep & 255n)] = node; keep++; }
        else h = fm(h, node.tag ^ BigInt(node.payload.length));
      }
      if ((r & 3) === 3) for (let s = 0; s < ringCap; s++) if ((s & 1) === 0) ring[s] = empty;
    }
    for (let j = 0; j < ringCap; j++) h = fm(h, hashNode(ring[j]));
    return fm(h, keep);
  };
  let sink = 0;
  const remset = () => {
    const table = new Array(remLen);
    for (let i = 0; i < remLen; i++) table[i] = { val: BigInt(i), tag: BigInt(i & 255) };
    for (let p = 0; p < 12; p++) sink += makeBlob(BigInt(p + 999), 4194304 / 16).length;
    let h = FNV_OFF;
    for (let r = 0; r < 40; r++) {
      const i1 = (r * 997 + 17) % remLen, i2 = (r * 1301 + 53) % remLen;
      table[i1] = { val: BigInt(r * 3 + 1), tag: BigInt(i1 & 255) };
      table[i2] = { val: BigInt(r * 5 + 2), tag: BigInt(i2 & 255) };
      for (let k = 0; k < 32; k++) h = fm(h, makeChain(BigInt(r * 1000 + k), 2, 16384).tag);
    }
    for (const it of table) h = fm(h, it.val ^ it.tag);
    if (sink < 0) throw new Error();
    return h;
  };
  const fatHandle = () => {
    const buf = makeBlob(424242n, 16384);
    const sl = buf.subarray(512, 4608);
    const bias = BigInt(sl[0]) + 7n;
    const nested = (x) => ((y) => (y + bias) & MASK64)((x * 3n) & MASK64);
    let acc = 0n;
    for (let r = 0; r < 200; r++) {
      const tmp = new Array(64);
      for (let j = 0; j < 64; j++) tmp[j] = nested(BigInt(r * 64 + j));
      acc = (acc + 64n + tmp[0]) & MASK64;
    }
    let h = fm(FNV_OFF, acc);
    for (let i = 0; i < sl.length; i += 8) h = fm(h, BigInt(sl[i] + i));
    return h;
  };
  const majorWavesFn = () => {
    let h = FNV_OFF;
    for (let w = 0; w < majorWaves; w++) {
      const keep = new Array(waveBlobs);
      for (let i = 0; i < waveBlobs; i++) keep[i] = makeBlob(BigInt(w) * 10007n + BigInt(i), waveBlobBytes);
      for (const b of keep) if (b.length > 0) h = fm(h, BigInt(b[0] ^ b[b.length - 1]) ^ BigInt(b.length));
    }
    return h;
  };
  const runOnce = (pr) => {
    const t0 = performance.now(); const h1 = survival(1), h2 = survival(25), h3 = survival(75);
    const t1 = performance.now(); const h4 = remset();
    const t2 = performance.now(); const h5 = fatHandle();
    const t3 = performance.now(); const h6 = majorWavesFn();
    const t4 = performance.now();
    if (pr) {
      console.log(`PHASE_MS=survival=${(t1 - t0).toFixed(6)}`);
      console.log(`PHASE_MS=remset=${(t2 - t1).toFixed(6)}`);
      console.log(`PHASE_MS=fat_handle=${(t3 - t2).toFixed(6)}`);
      console.log(`PHASE_MS=major_waves=${(t4 - t3).toFixed(6)}`);
      console.log(`RUN_MS=${(t4 - t0).toFixed(6)}`);
    }
    return fm(fm(fm(fm(fm(h1, h2), h3), h4), h5), h6);
  };
  for (let w = 0; w < warmup; w++) last = runOnce(false);
  for (let r = 0; r < runs; r++) last = runOnce(true);
} else if (bench === "13") {
  const n = parseInt(process.argv[5] ?? "1024", 10);
  const ops = parseInt(process.argv[6] ?? "2048", 10);
  const cowIters = parseInt(process.argv[7] ?? "8", 10);
  const ntN = Math.min(n, 1024);
  const FNV_OFF = 0xcbf29ce484222325n, FNV_PR = 1099511628211n;
  const fm = (h, v) => ((h ^ v) * FNV_PR) & MASK64;
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const churn = () => {
    const m = new Map();
    for (let i = 0; i < n; i++) m.set(i, sm64(BigInt(i)));
    let h = FNV_OFF, nextKey = n;
    for (let step = 0; step < ops; step++) {
      const rmKey = Number((sm64(BigInt(step)) & 0x7FFFFFFFn) % BigInt(nextKey));
      if (m.has(rmKey)) { h = fm(h, m.get(rmKey)); m.delete(rmKey); } else h = fm(h, MASK64);
      m.set(nextKey, sm64(BigInt(nextKey ^ step))); nextKey++;
    }
    h = fm(h, BigInt(m.size));
    for (const [k, v] of m.entries()) h = fm(fm(h, BigInt(k)), v);
    return h;
  };
  const lookupMiss = () => {
    const m = new Map();
    for (let i = 0; i < n; i++) m.set(`key_${i}`, (BigInt(i) * 17n) & MASK64);
    let h = FNV_OFF;
    for (let q = 0; q < ops; q++) {
      const k = (q & 1) === 0 ? `key_${(sm64(BigInt(q)) & 0x7FFFFFFFn) % BigInt(n)}` : `miss_${q}`;
      const v = m.get(k); h = fm(h, v !== undefined ? v : 0x55n);
    }
    return h;
  };
  const snapshotCow = () => {
    const m = new Map();
    for (let i = 0; i < n; i++) m.set(i, (BigInt(i) * 31n) & MASK64);
    let h = FNV_OFF;
    for (let k = 0; k < cowIters; k++) {
      const snap = new Map(m);
      const target = (k * 37) % n;
      m.set(target, (BigInt(k) * 131n) & MASK64);
      const v = snap.get(target); h = fm(h, v !== undefined ? v : (MASK64 - 6n));
    }
    return m.has(0) ? fm(h, m.get(0)) : h;
  };
  const nomTuple = () => {
    const tm = new Map(), nm = new Map();
    for (let i = 0; i < ntN; i++) {
      tm.set(`${i & 63}\0t_${i}`, BigInt(i));
      nm.set(((i / 64) | 0) * 64 + (i % 64), (BigInt(i) * 7n) & MASK64);
    }
    let h = FNV_OFF;
    for (let j = 0; j < ntN; j++) {
      const tv = tm.get(`${j & 63}\0t_${j}`); if (tv !== undefined) h = fm(h, tv);
      const nv = nm.get(((j / 64) | 0) * 64 + (j % 64)); if (nv !== undefined) h = fm(h, nv);
    }
    return h;
  };
  const runOnce = (pr) => {
    const t0 = performance.now(); const h1 = churn();
    const t1 = performance.now(); const h2 = lookupMiss();
    const t2 = performance.now(); const h3 = snapshotCow();
    const t3 = performance.now(); const h4 = nomTuple();
    const t4 = performance.now();
    if (pr) {
      console.log(`PHASE_MS=churn=${(t1 - t0).toFixed(6)}`);
      console.log(`PHASE_MS=lookup_miss=${(t2 - t1).toFixed(6)}`);
      console.log(`PHASE_MS=snapshot_cow=${(t3 - t2).toFixed(6)}`);
      console.log(`PHASE_MS=nom_tuple=${(t4 - t3).toFixed(6)}`);
      console.log(`RUN_MS=${(t4 - t0).toFixed(6)}`);
    }
    return fm(fm(fm(h1, h2), h3), h4);
  };
  for (let w = 0; w < warmup; w++) last = runOnce(false);
  for (let r = 0; r < runs; r++) last = runOnce(true);
} else if (bench === "14") {
  const total = parseInt(process.argv[5] ?? "4096", 10);
  const windowSz = parseInt(process.argv[6] ?? "64", 10);
  const waves = parseInt(process.argv[7] ?? "50", 10);
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const makeCh = () => {
    const q = [], rw = []; let closed = false;
    return {
      send(v) { if (rw.length > 0) rw.shift()({ done: false, value: v }); else q.push(v); },
      async recv() { if (q.length > 0) return { done: false, value: q.shift() }; if (closed) return { done: true }; return await new Promise((r) => rw.push(r)); },
      close() { closed = true; while (rw.length > 0) rw.shift()({ done: true }); },
    };
  };
  const pipeline = async (tot, slow) => {
    const ch = makeCh(), credits = makeCh();
    for (let i = 0; i < windowSz; i++) credits.send(1);
    let done = 0, cnt = 0n, sum = 0n, sq = 0n;
    const prods = Array.from({ length: 8 }, (_, pid) => (async () => {
      for (let idx = pid; idx < tot; idx += 8) {
        const tok = await credits.recv(); if (tok.done) break;
        ch.send(sm64(BigInt(idx) * 17n + 1n));
      }
      if (++done === 8) ch.close();
    })());
    const cons = Array.from({ length: 8 }, (_, cid) => (async () => {
      let lc = 0n, ls = 0n, lsq = 0n;
      while (true) {
        const it = await ch.recv(); if (it.done) break;
        let w = it.value;
        if (slow && cid === 0) for (let s = 0; s < 16; s++) w = sm64(w);
        lc++; ls = (ls + it.value) & MASK64; lsq = (lsq + it.value * it.value) & MASK64;
        if ((w & 1024n) === -1n) throw new Error();
        credits.send(1);
      }
      cnt += lc; sum = (sum + ls) & MASK64; sq = (sq + lsq) & MASK64;
    })());
    await Promise.all([...prods, ...cons]); credits.close();
    if (cnt !== BigInt(tot)) throw new Error("count mismatch");
    return (sm64(cnt) + sum + sq * 3n) & MASK64;
  };
  const cancelStorm = async () => {
    let defers = 0n;
    for (let w = 0; w < waves; w++) {
      const gate = makeCh();
      const ts = Array.from({ length: 8 }, () => (async () => { try { await gate.recv(); } finally { defers++; } })());
      gate.close(); await Promise.all(ts);
    }
    return sm64((defers * 997n + BigInt(waves)) & MASK64);
  };
  const runOnce = async (pr) => {
    const t0 = performance.now(); const h1 = await pipeline(total, false);
    const t1 = performance.now(); const h2 = await pipeline(Math.floor(total / 2), true);
    const t2 = performance.now(); const h3 = await cancelStorm();
    const t3 = performance.now();
    if (pr) {
      console.log(`PHASE_MS=balanced=${(t1 - t0).toFixed(6)}`);
      console.log(`PHASE_MS=slow_cons=${(t2 - t1).toFixed(6)}`);
      console.log(`PHASE_MS=cancel_storm=${(t3 - t2).toFixed(6)}`);
      console.log(`RUN_MS=${(t3 - t0).toFixed(6)}`);
    }
    return (sm64(h1) + sm64(h2) * 3n + h3) & MASK64;
  };
  for (let w = 0; w < warmup; w++) last = await runOnce(false);
  for (let r = 0; r < runs; r++) last = await runOnce(true);
} else if (bench === "15") {
  const n = parseInt(process.argv[5] ?? "65536", 10);
  const reps = parseInt(process.argv[6] ?? "8", 10);
  const cols = 64, rows = Math.floor(n / cols);
  const FNV_OFF = 0xcbf29ce484222325n, FNV_PR = 1099511628211n;
  const fm = (h, v) => ((h ^ v) * FNV_PR) & MASK64;
  const sm64 = (x) => {
    let z = (x + 0x9e3779b97f4a7c15n) & MASK64;
    z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
    return (z ^ (z >> 31n)) & MASK64;
  };
  const a = new Float64Array(n), b = new Float64Array(n), sb = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    a[i] = Number(sm64(101n + BigInt(i)) & 0xFFFFn);
    b[i] = Number(sm64(202n + BigInt(i)) & 0xFFFFn);
    sb[i] = Number(sm64(BigInt(i)) & 255n);
  }
  const kFwd = () => { let s = 0; for (let i = 0; i < n; i++) s += a[i] + b[i]; return s; };
  const kRev = () => { let s = 0; for (let i = n - 1; i >= 0; i--) s += a[i] + b[i]; return s; };
  const kSt2 = () => { let s = 0; for (let i = 0; i < n; i += 2) s += a[i] + b[i]; return s; };
  const kOff = () => { let s = 0; for (let i = 0; i < n - 1; i++) s += a[i + 1] - b[i]; return s; };
  const kCnd = () => { let s = 0; for (let i = 0; i < n; i++) s += a[i] > b[i] ? a[i] - b[i] : b[i] - a[i]; return s; };
  const k2d = () => { let s = 0; for (let r = 0; r < rows; r++) { const base = r * cols; for (let c = 0; c < cols; c++) s += a[base + c] * (r + 1); } return s; };
  const kSimd = () => { let s = 0; for (let o = 0; o + 16 <= n; o += 16) for (let k = 0; k < 16; k++) { const x = sb[o + k] + 3; s += x > 255 ? 255 : x; } return s; };
  const runOnce = (pr) => {
    let s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
    const t0 = performance.now(); for (let k = 0; k < reps; k++) s1 += kFwd();
    const t1 = performance.now(); for (let k = 0; k < reps; k++) s2 += kRev();
    const t2 = performance.now(); for (let k = 0; k < reps; k++) s3 += kSt2();
    const t3 = performance.now(); for (let k = 0; k < reps; k++) s4 += kOff();
    const t4 = performance.now(); for (let k = 0; k < reps; k++) s5 += kCnd();
    const t5 = performance.now(); for (let k = 0; k < reps; k++) s6 += k2d();
    const t6 = performance.now(); for (let k = 0; k < reps; k++) s7 += kSimd();
    const t7 = performance.now();
    if (pr) {
      console.log(`PHASE_MS=forward=${(t1 - t0).toFixed(6)}`);
      console.log(`PHASE_MS=reverse=${(t2 - t1).toFixed(6)}`);
      console.log(`PHASE_MS=stride2=${(t3 - t2).toFixed(6)}`);
      console.log(`PHASE_MS=offset=${(t4 - t3).toFixed(6)}`);
      console.log(`PHASE_MS=conditional=${(t5 - t4).toFixed(6)}`);
      console.log(`PHASE_MS=flat2d=${(t6 - t5).toFixed(6)}`);
      console.log(`PHASE_MS=simd_stream=${(t7 - t6).toFixed(6)}`);
      console.log(`RUN_MS=${(t7 - t0).toFixed(6)}`);
    }
    return fm(fm(fm(fm(fm(fm(fm(FNV_OFF, BigInt(s1) & MASK64), BigInt(s2) & MASK64), BigInt(s3) & MASK64), BigInt(s4) & MASK64), BigInt(s5) & MASK64), BigInt(s6) & MASK64), BigInt(s7) & MASK64);
  };
  for (let w = 0; w < warmup; w++) last = runOnce(false);
  for (let r = 0; r < runs; r++) last = runOnce(true);
} else if (bench === "16") {
  const n = parseInt(process.argv[5] ?? "256", 10);
  const baseIters = BigInt(process.argv[6] ?? "64");
  const FNV_OFF = 0xcbf29ce484222325n, FNV_PR = 1099511628211n;
  const fm = (h, v) => ((h ^ v) * FNV_PR) & MASK64;
  const burn = (seed, iters) => {
    let z = (BigInt(seed) + 0x9e3779b97f4a7c15n) & MASK64;
    for (let i = 0n; i < iters; i++) {
      z = ((z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n) & MASK64;
      z = ((z ^ (z >> 27n)) * 0x94d049bb133111ebn) & MASK64;
      z = (z ^ (z >> 31n)) & MASK64;
    }
    return z;
  };
  const buildCosts = (mode) => {
    const total = BigInt(n) * baseIters;
    const heavyN = mode === 1 ? Math.floor((n + 9) / 10) : (mode === 2 ? Math.min(n, 4) : n);
    const lightN = n - heavyN;
    const heavyTotal = mode === 1 ? (total * 55n) / 100n : (mode === 2 ? (total * 75n) / 100n : total);
    const lightTotal = total - heavyTotal;
    const hEach = heavyN > 0 ? heavyTotal / BigInt(heavyN) : 1n;
    const lEach = lightN > 0 ? lightTotal / BigInt(lightN) : 1n;
    const rem = total - (hEach * BigInt(heavyN) + lEach * BigInt(lightN));
    return Array.from({ length: n }, (_, i) => {
      const raw = i < heavyN ? hEach : lEach;
      const c = i === 0 ? raw + rem : raw;
      return c < 1n ? 1n : c;
    });
  };
  const runFlat = (costs) => {
    let h = FNV_OFF;
    for (let i = 0; i < n; i++) h = fm(h, burn(i, costs[i]));
    return h;
  };
  const groups = 16, innerN = Math.max(16, Math.floor(n / 16));
  const runNested = () => {
    let h = FNV_OFF;
    for (let g = 0; g < groups; g++) {
      let sum = 0n;
      for (let x = 0; x < innerN; x++) sum = (sum + burn(g * 1000 + x, baseIters)) & MASK64;
      h = fm(h, sum);
    }
    return h;
  };
  const cu = buildCosts(0), cm = buildCosts(1), ch = buildCosts(2);
  const runOnce = (pr) => {
    const t0 = performance.now(); const h1 = runFlat(cu);
    const t1 = performance.now(); const h2 = runFlat(cm);
    const t2 = performance.now(); const h3 = runFlat(ch);
    const t3 = performance.now(); const h4 = runNested();
    const t4 = performance.now();
    if (pr) {
      console.log(`PHASE_MS=uniform=${(t1 - t0).toFixed(6)}`);
      console.log(`PHASE_MS=mod_skew=${(t2 - t1).toFixed(6)}`);
      console.log(`PHASE_MS=heavy_skew=${(t3 - t2).toFixed(6)}`);
      console.log(`PHASE_MS=nested=${(t4 - t3).toFixed(6)}`);
      console.log(`RUN_MS=${(t4 - t0).toFixed(6)}`);
    }
    return fm(fm(fm(fm(FNV_OFF, h1), h2), h3), h4);
  };
  for (let w = 0; w < warmup; w++) last = runOnce(false);
  for (let r = 0; r < runs; r++) last = runOnce(true);
} else if (bench === "17") {
  const n = parseInt(process.argv[5] ?? "50000", 10);
  const errN = Math.floor(n / 10), mutIters = Math.floor(n / 50);
  const FNV_OFF = 0xcbf29ce484222325n, FNV_PR = 1099511628211n;
  const fm = (h, v) => ((h ^ v) * FNV_PR) & MASK64;
  const pDirect = () => {
    let acc = 17n;
    for (let i = 0; i < n; i++) { const k = BigInt(i); acc = (((acc * (k + 3n) + (acc >> 2n)) & MASK64) ^ ((k * 17n) & MASK64)) & MASK64; }
    return acc;
  };
  const pClosure = () => {
    const bias = 80n;
    const f = (x) => (((x * 3n + bias) & MASK64) ^ (x >> 1n)) & MASK64;
    let acc = 17n;
    for (let i = 0; i < n; i++) acc = f((acc + BigInt(i & 255)) & MASK64);
    return acc;
  };
  const pMega = () => {
    const tbl = [
      (a, b) => (a + b * 3n) & MASK64,
      (a, b) => ((a ^ b) * 5n + 1n) & MASK64,
      (a, b) => (a - b + (a >> 3n)) & MASK64,
      (a, b) => ((a * 7n) ^ (b + 13n)) & MASK64,
      (a, b) => ((a + 19n) ^ (b * 11n)) & MASK64,
      (a, b) => ((a + (b >> 1n)) * 9n) & MASK64,
      (a, b) => ((a ^ (b << 2n)) + 29n) & MASK64,
      (a, b) => (a * 13n - b * 2n) & MASK64,
    ];
    let acc = 17n;
    for (let i = 0; i < n; i++) acc = tbl[i & 7](acc, BigInt(i));
    return acc;
  };
  const ERR = new Error("low_freq_err");
  const pCleanup = () => {
    let c = 0n, errs = 0n, acc = 17n;
    const work = (x, dp) => { try { if (dp) throw ERR; return (x * 5n + 1n) & MASK64; } finally { c++; } };
    for (let i = 0; i < errN; i++) {
      if ((i % 100) === 0) { try { acc = work(acc, true); } catch { errs++; acc = (acc + BigInt(i)) & MASK64; } }
      else acc = work(acc, false);
    }
    return fm(fm(acc, c), errs);
  };
  const evenF = (m, k1, k2) => m === 0 ? k1 : (oddF(m - 1, k1, k2) + BigInt(m)) & MASK64;
  const oddF = (m, k1, k2) => m === 0 ? k2 : (evenF(m - 1, k1, k2) ^ BigInt(m)) & MASK64;
  const pMutual = () => {
    let acc = 0n;
    for (let i = 0; i < mutIters; i++) { const s = BigInt(i & 63); acc = fm(acc, (evenF(120, s + 3n, s * 5n) + oddF(119, s + 3n, s * 5n)) & MASK64); }
    return acc;
  };
  const runOnce = (pr) => {
    const t0 = performance.now(); const h1 = pDirect();
    const t1 = performance.now(); const h2 = pClosure();
    const t2 = performance.now(); const h3 = pMega();
    const t3 = performance.now(); const h4 = pCleanup();
    const t4 = performance.now(); const h5 = pMutual();
    const t5 = performance.now();
    if (pr) {
      console.log(`PHASE_MS=direct=${(t1 - t0).toFixed(6)}`);
      console.log(`PHASE_MS=closure=${(t2 - t1).toFixed(6)}`);
      console.log(`PHASE_MS=megamorphic=${(t3 - t2).toFixed(6)}`);
      console.log(`PHASE_MS=cleanup=${(t4 - t3).toFixed(6)}`);
      console.log(`PHASE_MS=mutual=${(t5 - t4).toFixed(6)}`);
      console.log(`RUN_MS=${(t5 - t0).toFixed(6)}`);
    }
    return fm(fm(fm(fm(fm(FNV_OFF, h1), h2), h3), h4), h5);
  };
  for (let w = 0; w < warmup; w++) last = runOnce(false);
  for (let r = 0; r < runs; r++) last = runOnce(true);
}
console.log(`CHECKSUM=${last.toString(16).padStart(16, "0")}`);
