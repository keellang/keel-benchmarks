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
      for (let r = 0; r < 256; r++) {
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
}
console.log(`CHECKSUM=${last.toString(16).padStart(16, "0")}`);
