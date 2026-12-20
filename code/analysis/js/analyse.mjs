#!/usr/bin/env node
// IR-010 Tier 1: second (independent) implementation of the statistical
// specification v1.0, sections 3 to 7, with the random numbers of section 13
// and the file formats of section 15. Node standard library only.
//
// Usage: node analyse.mjs <input_dir> <output_dir>

import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

export const LANGS = ['HINGLISH', 'HI-ROM', 'HI-DEV', 'EN'];
export const VARIANTS = ['BM25', 'E5', 'BGE', 'GEN-Q8', 'GEN-BF16', 'BIO-Q8', 'BIO-BF16'];
export const INDEXES = ['TA', 'A'];
export const METRICS = ['rr10', 'hit1', 'hit5', 'hit10', 'rruncut'];
export const VERSIONS = ['expected', 'identifier', 'best', 'worst'];
export const B_SAMPLES = 99999;
export const SEED_BOOT = 20261220n;
export const SEED_SIGN_S10 = 20261221n; // + 0,1,2,3 in the order of LANGS
export const SEED_SIGN_INTERACTION = 20261227n;
export const LN40 = 3.688879454; // as written in the specification, S11
export const Z975 = 1.959964; // as written in the specification, S10(c)

// ---------------------------------------------------------------- section 13

const MASK64 = (1n << 64n) - 1n;

export class SplitMix64 {
  constructor(seed) {
    this.state = BigInt(seed) & MASK64;
  }
  next() {
    this.state = (this.state + 0x9E3779B97F4A7C15n) & MASK64;
    let z = this.state;
    z = ((z ^ (z >> 30n)) * 0xBF58476D1CE4E5B9n) & MASK64;
    z = ((z ^ (z >> 27n)) * 0x94D049BB133111EBn) & MASK64;
    return z ^ (z >> 31n);
  }
}

export function checkSplitMix64() {
  const want = [
    [0n, [16294208416658607535n, 7960286522194355700n, 487617019471545679n]],
    [20261220n, [12676541181996909684n, 7850112793793514625n, 6678593452372236451n]],
  ];
  for (const [seed, outs] of want) {
    const g = new SplitMix64(seed);
    for (const o of outs) {
      const got = g.next();
      if (got !== o) return false;
    }
  }
  return true;
}

// Bootstrap index stream. Returns a typed array of length B * n. For sample s,
// entries s*n ... s*n+n-1 hold question indices (sampling order, 0-based),
// laid out area by area in design order.
export function makeBootIndex(design, seed = SEED_BOOT, B = B_SAMPLES) {
  const n = design.n;
  const idx = n <= 65535 ? new Uint16Array(B * n) : new Uint32Array(B * n);
  const rng = new SplitMix64(seed);
  const two64 = 1n << 64n;
  const groups = design.groups;
  const nhBig = groups.map((g) => BigInt(g.length));
  const limits = nhBig.map((nh) => nh * (two64 / nh));
  let p = 0;
  for (let s = 0; s < B; s++) {
    for (let h = 0; h < groups.length; h++) {
      const g = groups[h];
      const nh = g.length;
      const nb = nhBig[h];
      const lim = limits[h];
      for (let k = 0; k < nh; k++) {
        let u = rng.next();
        while (u >= lim) u = rng.next();
        idx[p++] = g[Number(u % nb)];
      }
    }
  }
  return idx;
}

// Sign vectors. Int8Array of length B * n holding +1 / -1.
export function makeSigns(seed, n, B = B_SAMPLES) {
  const out = new Int8Array(B * n);
  const rng = new SplitMix64(seed);
  const words = Math.ceil(n / 64);
  let p = 0;
  for (let v = 0; v < B; v++) {
    for (let wI = 0; wI < words; wI++) {
      const u = rng.next();
      const lo = Number(u & 0xFFFFFFFFn);
      const hi = Number(u >> 32n);
      const cnt = Math.min(64, n - wI * 64);
      for (let bit = 0; bit < cnt; bit++) {
        const on = bit < 32 ? (lo >>> bit) & 1 : (hi >>> (bit - 32)) & 1;
        out[p++] = on ? 1 : -1;
      }
    }
  }
  return out;
}

// ------------------------------------------------------- sections 3 and 4

function metricAt(metric, r) {
  switch (metric) {
    case 'rr10': return r <= 10 ? 1 / r : 0;
    case 'hit1': return r <= 1 ? 1 : 0;
    case 'hit5': return r <= 5 ? 1 : 0;
    case 'hit10': return r <= 10 ? 1 : 0;
    case 'rruncut': return 1 / r;
    default: throw new Error('unknown metric ' + metric);
  }
}

// Four versions of every metric from g, m, b. notRetrieved forces zeros.
export function metricsFromGMB(g, m, b, notRetrieved = false) {
  const out = {};
  for (const metric of METRICS) {
    if (notRetrieved) {
      out[metric] = { expected: 0, identifier: 0, best: 0, worst: 0 };
      continue;
    }
    let sum = 0;
    for (let r = g + 1; r <= g + m + 1; r++) sum += metricAt(metric, r);
    out[metric] = {
      expected: sum / (m + 1),
      identifier: metricAt(metric, g + 1 + b),
      best: metricAt(metric, g + 1),
      worst: metricAt(metric, g + m + 1),
    };
  }
  return out;
}

// g, m, b for one query from the written score fields.
// fields: array of score strings in corpus order. col: target column.
// idNum: array of BigInt work numbers. Scores are compared as parsed numbers.
export function rankFromScores(fields, col, idNum, offset = 0) {
  const t = fields[offset + col];
  const s = Number(t);
  const tid = idNum[col];
  let g = 0, m = 0, b = 0, negZero = 0;
  const N = idNum.length;
  for (let j = 0; j < N; j++) {
    const f = fields[offset + j];
    const v = Number(f);
    if (f.length === 0 || !Number.isFinite(v)) {
      throw new Error(`FAULT: score that is not a finite number ("${f}") at document column ${j}`);
    }
    if (v === 0 && f.charCodeAt(0) === 45) negZero++;
    if (v > s) g++;
    else if (v === s && j !== col) { m++; if (idNum[j] < tid) b++; }
  }
  return { g, m, b, s, negZero };
}

// ------------------------------------------------------------- section 1

// areaNumbers: per question, in sampling order.
export function makeDesign(areaNumbers) {
  const n = areaNumbers.length;
  if (n < 2) throw new Error('fewer than 2 questions: nothing can be analysed');
  const distinct = [...new Set(areaNumbers)].sort((a, b) => a - b);
  let groups = distinct.map((a) => {
    const g = [];
    for (let i = 0; i < n; i++) if (areaNumbers[i] === a) g.push(i);
    return g;
  });
  let stratified = true;
  let areas = distinct.map((a, k) => ({ area_number: a, n_h: groups[k].length }));
  if (groups.some((g) => g.length < 2)) {
    stratified = false;
    groups = [Array.from({ length: n }, (_, i) => i)];
  }
  const H = groups.length;
  const w = new Float64Array(n);
  for (const g of groups) for (const i of g) w[i] = 1 / (H * g.length);
  let sumW2 = 0;
  for (let i = 0; i < n; i++) sumW2 += w[i] * w[i];
  const identity = (n <= 65535 ? Uint16Array : Uint32Array).from(groups.flat());
  return { n, H, groups, w, sumW2, stratified, areas, identity };
}

// D = M(x) and V = V(x) for the questions listed in idx[off .. off+n-1]
// (area by area). If every value drawn in an area is identical the area mean
// is that value and its variance is exactly 0 (see report: floating point).
let _D = 0, _V = 0;
function stat(x, idx, off, design) {
  const groups = design.groups;
  const H = groups.length;
  let p = off;
  let dSum = 0, vSum = 0;
  for (let h = 0; h < H; h++) {
    const nh = groups[h].length;
    const first = x[idx[p]];
    let sum = 0;
    let same = true;
    for (let k = 0; k < nh; k++) {
      const v = x[idx[p + k]];
      sum += v;
      if (v !== first) same = false;
    }
    if (same) {
      dSum += first;
    } else {
      const mean = sum / nh;
      let ss = 0;
      for (let k = 0; k < nh; k++) {
        const dv = x[idx[p + k]] - mean;
        ss += dv * dv;
      }
      dSum += mean;
      vSum += ss / (nh - 1) / nh;
    }
    p += nh;
  }
  _D = dSum / H;
  _V = vSum / (H * H);
}

export function estimate(x, design) {
  stat(x, design.identity, 0, design);
  return { D: _D, V: _V };
}

// ------------------------------------------------------------ section 5.2

// boot: { idx, B }. opts.test false gives estimate and interval only.
// opts.keepDstar keeps the sorted D* values (for S10).
export function studentised(x, design, boot, opts = {}) {
  const test = opts.test !== false;
  const { D, V } = estimate(x, design);
  const base = { n: design.n, H: design.H, estimate: D, variance: V, se: Math.sqrt(V) };
  if (V === 0) {
    if (!test) return { ...base, status: 'no_variation', mark: 'no variation', ci_lo: D, ci_hi: D };
    if (D === 0) {
      const r = { ...base, status: 'degenerate_zero', ci_lo: 0, ci_hi: 0 };
      if (test) { r.t = null; r.p = 1; r.p_for_holm = 1; r.p_mc_se = 0; }
      return r;
    }
    const r = {
      ...base, status: 'not_computable', reason: 'not computable: no variation within areas',
      ci_lo: 'not computable', ci_hi: 'not computable', raw_differences: Array.from(x),
    };
    if (test) { r.t = null; r.p = null; r.p_for_holm = 1; }
    return r;
  }
  const SE = Math.sqrt(V);
  const t = D / SE;
  const B = boot.B, n = design.n, idx = boot.idx;
  const tstar = new Float64Array(B);
  const dstar = opts.keepDstar ? new Float64Array(B) : null;
  let ge = 0, le = 0, near = 0, nVzero = 0;
  for (let s = 0; s < B; s++) {
    stat(x, idx, s * n, design);
    const Ds = _D, Vs = _V;
    let ts;
    if (Vs === 0) {
      nVzero++;
      // ruling 21: D* equals D when within 1e-9
      ts = Ds > D + 1e-9 ? Infinity : Ds < D - 1e-9 ? -Infinity : 0;
    } else {
      ts = (Ds - D) / Math.sqrt(Vs);
    }
    tstar[s] = ts;
    if (dstar) dstar[s] = Ds;
    // ruling 30: t* within 1e-9 of t counts as equal to it
    if (ts >= t - 1e-9) ge++;
    if (ts <= t + 1e-9) le++;
    if (Math.abs(ts - t) <= 1e-9) near++;
  }
  tstar.sort();
  const qLo = tstar[2500 - 1];
  const qHi = tstar[97500 - 1];
  const r = {
    ...base, status: 'ok', t,
    q_lo: qLo, q_hi: qHi,
    ci_lo: Number.isFinite(qHi) ? D - qHi * SE : 'unbounded',
    ci_hi: Number.isFinite(qLo) ? D - qLo * SE : 'unbounded',
    n_samples_variance_zero: nVzero,
    n_tstar_within_1e9_of_t: near,
  };
  if (test) {
    const a = (1 + ge) / 100000;
    const c = (1 + le) / 100000;
    const p = Math.min(1, 2 * Math.min(a, c));
    r.n_tstar_ge_t = ge;
    r.n_tstar_le_t = le;
    r.p = p;
    r.p_for_holm = p;
    r.p_mc_se = Math.sqrt(p * (1 - p) / 99999);
  }
  if (dstar) { dstar.sort(); r._dstarSorted = dstar; }
  return r;
}

// ------------------------------------------------------------ section 5.3

// Holm adjusted p-values. The input order is the stated tie order.
// Family size is p.length (the specification writes 5 - j for a family of 4).
export function holm(p) {
  const mFam = p.length;
  const order = p.map((v, i) => i).sort((i, j) => (p[i] - p[j]) || (i - j));
  const adj = new Array(mFam);
  let running = 0;
  for (let k = 0; k < mFam; k++) {
    const val = Math.min(1, (mFam - k) * p[order[k]]);
    if (val > running) running = val;
    adj[order[k]] = running;
  }
  return adj;
}

function applyHolm(results) {
  const p = results.map((r) => r.p_for_holm);
  const adj = holm(p);
  const order = p.map((v, i) => i).sort((i, j) => (p[i] - p[j]) || (i - j));
  order.forEach((idx, k) => { results[idx].holm_rank = k + 1; });
  results.forEach((r, k) => {
    r.holm_adjusted_p = adj[k];
    r.holm_rejected = adj[k] < 0.05;
    r.outcome = r.status === 'not_computable' ? 'not computable, not rejected'
      : (adj[k] < 0.05 ? 'rejected' : 'not rejected');
  });
}

// TEST object of results_schema.md section 4.1 (with the HOLM keys if set).
export function toTest(r) {
  const ok = r.status === 'ok';
  const o = {
    status: ok ? 'ok' : r.status === 'degenerate_zero' ? 'degenerate: V = 0 and D = 0' : 'not computable: no variation within areas',
    n: r.n, estimate: r.estimate, variance: r.variance, se: r.se,
    t: ok ? r.t : null,
    n_ge: ok ? r.n_tstar_ge_t : null,
    n_le: ok ? r.n_tstar_le_t : null,
    n_near_ties: ok ? r.n_tstar_within_1e9_of_t : null,
    p: r.status === 'not_computable' ? null : r.p,
    p_mc_se: r.status === 'not_computable' ? null : r.p_mc_se,
    p_for_holm: r.p_for_holm,
    q_lo: ok ? r.q_lo : null,
    q_hi: ok ? r.q_hi : null,
    ci_lower: r.ci_lo, ci_upper: r.ci_hi,
    n_zero_variance_samples: ok ? r.n_samples_variance_zero : 0,
    raw_values: r.status === 'not_computable' ? r.raw_differences : null,
  };
  if (r.holm_rank !== undefined) {
    o.holm_rank = r.holm_rank; o.holm_adjusted_p = r.holm_adjusted_p;
    o.holm_rejected = r.holm_rejected; o.outcome = r.outcome;
  }
  return o;
}

// INTERVAL object of results_schema.md section 4.3.
export function toInterval(r) {
  const ok = r.status === 'ok';
  return {
    status: ok ? 'ok' : 'no variation',
    n: r.n, estimate: r.estimate, variance: r.variance, se: r.se,
    q_lo: ok ? r.q_lo : null, q_hi: ok ? r.q_hi : null,
    ci_lower: r.ci_lo, ci_upper: r.ci_hi,
    n_zero_variance_samples: ok ? r.n_samples_variance_zero : 0,
  };
}

// ------------------------------------------------------------ section 5.5

export function topTenTable(hB, hG) {
  let both = 0, bOnly = 0, gOnly = 0, neither = 0;
  for (let i = 0; i < hB.length; i++) {
    both += hB[i] * hG[i];
    bOnly += hB[i] * (1 - hG[i]);
    gOnly += (1 - hB[i]) * hG[i];
    neither += (1 - hB[i]) * (1 - hG[i]);
  }
  return { both, bio_only: bOnly, gen_only: gOnly, neither };
}

function isFrac(v) { return v !== 0 && v !== 1; }

export function tables55(d, D, h) {
  // h: {expB, expG, bestB, bestG, worstB, worstG}
  const n = d.length;
  const expected = topTenTable(h.expB, h.expG);
  const best = topTenTable(h.bestB, h.bestG);
  const worst = topTenTable(h.worstB, h.worstG);
  let nFrac = 0;
  for (let i = 0; i < n; i++) if (isFrac(h.expB[i]) || isFrac(h.expG[i])) nFrac++;
  const size = { 'below_minus_0.5': 0, 'minus_0.5_to_below_0': 0, exactly_0: 0, 'above_0_to_0.5': 0, 'above_0.5': 0 };
  let reordered = 0, largePos = 0, largeNeg = 0;
  for (let i = 0; i < n; i++) {
    const v = d[i];
    if (v < -0.5) size['below_minus_0.5']++;
    else if (v < 0) size['minus_0.5_to_below_0']++;
    else if (v === 0) size.exactly_0++;
    else if (v <= 0.5) size['above_0_to_0.5']++;
    else size['above_0.5']++;
    if (h.expB[i] === 1 && h.expG[i] === 1 && v !== 0) reordered++;
    if (v >= 0.5) largePos++;
    if (v <= -0.5) largeNeg++;
  }
  const k = D > 0 ? largeNeg : D < 0 ? largePos : null;
  return {
    n,
    top_ten: { expected, n_fractional: nFrac, best, worst },
    size_counts: size,
    found_vs_reordered: {
      expected_exactly_one_in_top_ten: expected.bio_only + expected.gen_only,
      n_both_in_top_ten_and_d_nonzero: reordered,
    },
    rare_event: {
      k, 'n_at_or_above_0.5': largePos, 'n_at_or_below_minus_0.5': largeNeg,
      rough_guide_frequency: 3 / n,
    },
  };
}

// --------------------------------------------------------- normal functions

const SQRT2PI = Math.sqrt(2 * Math.PI);

// Upper tail of the standard normal for x >= 0.
function normalQ(x) {
  const phi = Math.exp(-0.5 * x * x) / SQRT2PI;
  if (x < 3) {
    let term = x, sum = x;
    for (let k = 1; k < 500; k++) {
      term *= (x * x) / (2 * k + 1);
      sum += term;
      if (term < 1e-18 * sum) break;
    }
    return 0.5 - phi * sum;
  }
  let f = x;
  for (let k = 300; k >= 1; k--) f = x + k / f;
  return phi / f;
}

export function normalCdf(x) {
  return x >= 0 ? 1 - normalQ(x) : normalQ(-x);
}

export function normalInv(p) {
  if (!(p > 0 && p < 1)) throw new Error('normalInv needs 0 < p < 1');
  if (p > 0.5) return -normalInv(1 - p) + 0; // symmetric; exact enough for 1 - p
  // Acklam's approximation as the starting value, then refined.
  const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
    1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
  const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
    6.680131188771972e+01, -1.328068155288572e+01];
  const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
    -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
  const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
    3.754408661907416e+00];
  let x;
  if (p < 0.02425) {
    const q = Math.sqrt(-2 * Math.log(p));
    x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
      ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  } else {
    const q = p - 0.5;
    const r = q * q;
    x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q /
      (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }
  for (let it = 0; it < 50; it++) {
    const e = normalCdf(x) - p;
    const u = e * SQRT2PI * Math.exp(0.5 * x * x);
    const step = u / (1 + 0.5 * x * u);
    x -= step;
    if (Math.abs(step) < 1e-15 * Math.max(1, Math.abs(x))) break;
  }
  return x;
}

// ------------------------------------------------------------------- S10

export function signFlipTest(d, design, signs, B = B_SAMPLES) {
  const n = d.length;
  const wd = new Float64Array(n);
  let T = 0;
  for (let i = 0; i < n; i++) { wd[i] = design.w[i] * d[i]; T += wd[i]; }
  const thr = Math.abs(T) - 1e-12;
  const absT = Math.abs(T);
  let count = 0, near = 0;
  for (let v = 0; v < B; v++) {
    const off = v * n;
    let Ts = 0;
    for (let i = 0; i < n; i++) Ts += signs[off + i] * wd[i];
    if (Math.abs(Ts) >= thr) count++;
    if (Math.abs(Math.abs(Ts) - absT) <= 1e-9) near++;
  }
  const p = (1 + count) / 100000;
  return { T, n_ge: count, n_near_ties: near, p, excludes_zero: p < 0.05 };
}

export function jackknife(x, design) {
  const n = x.length;
  const H = design.H;
  const J = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let dSum = 0;
    for (const g of design.groups) {
      let sum = 0, cnt = 0;
      for (const q of g) if (q !== i) { sum += x[q]; cnt++; }
      dSum += sum / cnt;
    }
    J[i] = dSum / H;
  }
  return J;
}

export function bcaInterval(x, design, D, dstarSorted) {
  const B = dstarSorted.length;
  let below = 0, near = 0;
  for (let s = 0; s < B; s++) {
    if (dstarSorted[s] < D - 1e-9) below++; // ruling 21
    if (Math.abs(dstarSorted[s] - D) <= 1e-9) near++;
  }
  const out = {
    status: 'ok', n_below: below, n_near_ties: near, z0: null, a: null,
    level_lower: null, level_upper: null, pos_lower: null, pos_upper: null,
    lower: 'not computable', upper: 'not computable', excludes_zero: null,
  };
  const nc = (why) => { out.status = 'not computable: ' + why; return out; };
  if (below === 0 || below === B) return nc('share of D* below D is 0 or 1');
  const z0 = normalInv(below / B);
  out.z0 = z0;
  const J = jackknife(x, design);
  let Jbar = 0;
  for (let i = 0; i < J.length; i++) Jbar += J[i];
  Jbar /= J.length;
  let s2 = 0, s3 = 0;
  for (let i = 0; i < J.length; i++) {
    const e = Jbar - J[i];
    s2 += e * e;
    s3 += e * e * e;
  }
  if (s2 === 0) return nc('jackknife denominator is 0');
  const acc = s3 / (6 * Math.pow(s2, 1.5));
  out.a = acc;
  const pos = [];
  const levels = [];
  for (const z of [-Z975, Z975]) {
    const den = 1 - acc * (z0 + z);
    if (!(den > 0)) return nc('1 - a x (z0 + z) is 0 or negative');
    const level = normalCdf(z0 + (z0 + z) / den);
    levels.push(level);
    pos.push(Math.min(B, Math.max(1, Math.ceil(level * B))));
  }
  [out.level_lower, out.level_upper] = levels;
  [out.pos_lower, out.pos_upper] = pos;
  const lo = dstarSorted[pos[0] - 1];
  const hi = dstarSorted[pos[1] - 1];
  if (lo > hi) return nc('lower end above upper end');
  out.lower = lo; out.upper = hi;
  out.excludes_zero = intervalExcludesZero(lo, hi);
  return out;
}

// ------------------------------------------------------------------- S11

export function hoeffding(D, sumW2) {
  const E = Math.sqrt(2 * LN40 * sumW2);
  const lo = Math.max(-1, D - E);
  const hi = Math.min(1, D + E);
  return {
    half_width: E, lower: lo, upper: hi,
    p_h: Math.min(1, 2 * Math.exp(-(D * D) / (2 * sumW2))),
    excludes_zero: lo > 0 || hi < 0,
  };
}

// -------------------------------------------------------------- section 7

// Jacobi eigen-decomposition of a symmetric 3 by 3 matrix (array of rows).
export function symEigen3(A) {
  const a = A.map((r) => r.slice());
  const v = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
  for (let sweep = 0; sweep < 100; sweep++) {
    const off = Math.abs(a[0][1]) + Math.abs(a[0][2]) + Math.abs(a[1][2]);
    if (off === 0) break;
    const scale = Math.abs(a[0][0]) + Math.abs(a[1][1]) + Math.abs(a[2][2]);
    if (off < 1e-300 || off <= 1e-18 * scale) break;
    for (const [p, q] of [[0, 1], [0, 2], [1, 2]]) {
      if (a[p][q] === 0) continue;
      const theta = (a[q][q] - a[p][p]) / (2 * a[p][q]);
      const t = Math.sign(theta || 1) / (Math.abs(theta) + Math.sqrt(theta * theta + 1));
      const c = 1 / Math.sqrt(t * t + 1);
      const s = t * c;
      for (let k = 0; k < 3; k++) {
        const akp = a[k][p], akq = a[k][q];
        a[k][p] = c * akp - s * akq;
        a[k][q] = s * akp + c * akq;
      }
      for (let k = 0; k < 3; k++) {
        const apk = a[p][k], aqk = a[q][k];
        a[p][k] = c * apk - s * aqk;
        a[q][k] = s * apk + c * aqk;
      }
      for (let k = 0; k < 3; k++) {
        const vkp = v[k][p], vkq = v[k][q];
        v[k][p] = c * vkp - s * vkq;
        v[k][q] = s * vkp + c * vkq;
      }
    }
  }
  const pairs = [0, 1, 2].map((k) => ({ value: a[k][k], vector: [v[0][k], v[1][k], v[2][k]] }));
  pairs.sort((x, y) => y.value - x.value);
  return pairs;
}

export function pseudoInverse3(A) {
  const eig = symEigen3(A);
  const largest = eig[0].value;
  const P = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  let kept = 0;
  for (const e of eig) {
    if (!(largest > 0) || e.value < 1e-10 * largest) { e.value = 0; continue; } // treated as zero, written as 0
    kept++;
    for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) P[r][c] += e.vector[r] * e.vector[c] / e.value;
  }
  return { pinv: P, eigenvalues: eig.map((e) => e.value), eigenvectors: eig.map((e) => e.vector), rank: kept };
}

function quad(P, c) {
  let W = 0;
  for (let r = 0; r < 3; r++) for (let k = 0; k < 3; k++) W += c[r] * P[r][k] * c[k];
  return W;
}

export function jointTest(c, design, signs, B = B_SAMPLES) {
  // c: [c1, c2, c3], each a Float64Array over questions.
  const n = design.n, w = design.w;
  const cbar = [0, 0, 0];
  const S0 = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for (let i = 0; i < n; i++) {
    for (let r = 0; r < 3; r++) {
      cbar[r] += w[i] * c[r][i];
      for (let k = 0; k < 3; k++) S0[r][k] += w[i] * w[i] * c[r][i] * c[k][i];
    }
  }
  if (S0.every((row) => row.every((v) => v === 0))) {
    return { status: 'S0 is the zero matrix', cbar, S0, eigenvalues: [0, 0, 0], rank: 0, W: null, n_ge: null, n_near_ties: null, p: 1 };
  }
  const { pinv, eigenvalues, rank } = pseudoInverse3(S0);
  const W = quad(pinv, cbar);
  const thr = W - 1e-12;
  const wc = [0, 1, 2].map((r) => { const a = new Float64Array(n); for (let i = 0; i < n; i++) a[i] = w[i] * c[r][i]; return a; });
  let count = 0, near = 0;
  const cs = [0, 0, 0];
  for (let v = 0; v < B; v++) {
    const off = v * n;
    let a0 = 0, a1 = 0, a2 = 0;
    for (let i = 0; i < n; i++) {
      const s = signs[off + i];
      a0 += s * wc[0][i]; a1 += s * wc[1][i]; a2 += s * wc[2][i];
    }
    cs[0] = a0; cs[1] = a1; cs[2] = a2;
    const Ws = quad(pinv, cs);
    if (Ws >= thr) count++;
    if (Math.abs(Ws - W) <= 1e-9) near++;
  }
  return { status: 'ok', cbar, S0, eigenvalues, rank, W, n_ge: count, n_near_ties: near, p: (1 + count) / 100000 };
}

// Ruling 7: three tie counts over the n queries of one language (li) of a
// store, not-retrieved queries left out and counted on their own.
export function tieCounts(st, n, li) {
  const cnt = { n_not_retrieved: 0, n_any_tie: 0, n_tie_touches_top_ten: 0, n_tie_crosses_cutoff: 0 };
  for (let i = 0; i < n; i++) {
    const r = i * 4 + li;
    if (st.nr[r]) { cnt.n_not_retrieved++; continue; }
    const g = st.g[r], m = st.m[r];
    if (m > 0) {
      cnt.n_any_tie++;
      if (g + 1 <= 10) {
        cnt.n_tie_touches_top_ten++;
        if (g + m + 1 > 10) cnt.n_tie_crosses_cutoff++;
      }
    }
  }
  return cnt;
}

// Ruling 15: an interval excludes zero when both ends are finite and strictly
// on the same side of zero. Returns null for a non-computable interval.
export function intervalExcludesZero(lo, hi) {
  if (lo === 'not computable' || hi === 'not computable') return null;
  if (typeof lo !== 'number' || typeof hi !== 'number' || !Number.isFinite(lo) || !Number.isFinite(hi)) return false;
  return (lo > 0 && hi > 0) || (lo < 0 && hi < 0);
}

// ------------------------------------------------------------- file input

function readLines(file) {
  const txt = fs.readFileSync(file, 'utf8');
  const lines = txt.split('\n');
  if (lines.length && lines[lines.length - 1] === '') lines.pop();
  return lines;
}

function readInputs(inDir) {
  const ids = readLines(path.join(inDir, 'corpus_ids.txt'));
  const idNum = ids.map((id, k) => {
    if (!/^W[0-9]+$/.test(id)) throw new Error(`corpus_ids.txt line ${k + 1}: identifier "${id}" is not W followed by digits`);
    return BigInt(id.slice(1));
  });
  const colOf = new Map();
  ids.forEach((id, k) => {
    if (colOf.has(id)) throw new Error(`corpus_ids.txt: duplicate identifier ${id}`);
    colOf.set(id, k);
  });
  const qLines = readLines(path.join(inDir, 'questions.tsv'));
  const header = qLines[0].split('\t');
  if (header[0] !== 'qid' || header[1] !== 'area_number' || header[2] !== 'target_id') {
    throw new Error('questions.tsv: header must be qid, area_number, target_id');
  }
  const questions = qLines.slice(1).map((line, k) => {
    const f = line.split('\t');
    if (f.length !== 3) throw new Error(`questions.tsv line ${k + 2}: expected 3 fields`);
    const area = Number(f[1]);
    if (!Number.isInteger(area)) throw new Error(`questions.tsv line ${k + 2}: area_number is not a whole number`);
    if (!colOf.has(f[2])) throw new Error(`questions.tsv line ${k + 2}: target ${f[2]} is not in the corpus`);
    return { qid: f[0], area, target: f[2], col: colOf.get(f[2]) };
  });
  const seen = new Set();
  for (const q of questions) { if (seen.has(q.qid)) throw new Error(`questions.tsv: duplicate qid ${q.qid}`); seen.add(q.qid); }
  return { ids, idNum, questions };
}

function newStore(n) {
  const len = n * 4;
  const metrics = {};
  for (const mt of METRICS) {
    metrics[mt] = {};
    for (const ver of VERSIONS) metrics[mt][ver] = new Float64Array(len);
  }
  return { g: new Int32Array(len), m: new Int32Array(len), b: new Int32Array(len), nr: new Uint8Array(len), metrics, negZero: 0 };
}

function readScoreFile(file, variant, inputs) {
  const { idNum, questions } = inputs;
  const n = questions.length, N = idNum.length;
  const text = zlib.gunzipSync(fs.readFileSync(file), { maxOutputLength: 2 ** 31 - 1 }).toString('utf8');
  const store = newStore(n);
  let pos = 0, row = 0;
  while (pos < text.length) {
    let end = text.indexOf('\n', pos);
    if (end === -1) end = text.length;
    const line = text.slice(pos, end);
    pos = end + 1;
    if (row >= n * 4) throw new Error(`FAULT: ${file}: more than ${n * 4} rows`);
    const fields = line.split('\t');
    if (fields.length !== N + 2) throw new Error(`FAULT: ${file} row ${row + 1}: ${fields.length - 2} scores, expected ${N}`);
    const qi = row >> 2, li = row & 3;
    if (fields[0] !== questions[qi].qid) throw new Error(`FAULT: ${file} row ${row + 1}: qid ${fields[0]}, expected ${questions[qi].qid}`);
    if (fields[1] !== LANGS[li]) throw new Error(`FAULT: ${file} row ${row + 1}: language ${fields[1]}, expected ${LANGS[li]}`);
    const r = rankFromScores(fields, questions[qi].col, idNum, 2);
    const notRetrieved = variant === 'BM25' && r.s === 0;
    store.negZero += r.negZero;
    store.g[row] = r.g; store.m[row] = r.m; store.b[row] = r.b; store.nr[row] = notRetrieved ? 1 : 0;
    const mm = metricsFromGMB(r.g, r.m, r.b, notRetrieved);
    for (const mt of METRICS) for (const ver of VERSIONS) store.metrics[mt][ver][row] = mm[mt][ver];
    row++;
  }
  if (row !== n * 4) throw new Error(`FAULT: ${file}: ${row} rows, expected ${n * 4}`);
  return store;
}

// --------------------------------------------------------------- the run

function jsonReplacer(key, v) {
  if (key.startsWith('_')) return undefined;
  if (typeof v === 'number' && !Number.isFinite(v)) return Number.isNaN(v) ? 'nan' : (v > 0 ? 'inf' : '-inf');
  if (ArrayBuffer.isView(v)) return Array.from(v);
  return v;
}

function sub(a, b) {
  const o = new Float64Array(a.length);
  for (let i = 0; i < a.length; i++) o[i] = a[i] - b[i];
  return o;
}

export function runAnalysis(inDir, outDir, log = () => {}) {
  if (!checkSplitMix64()) throw new Error('SplitMix64 check values of section 13 failed: abort');
  const t0 = Date.now();
  const inputs = readInputs(inDir);
  const { questions, ids } = inputs;
  const n = questions.length;
  const design = makeDesign(questions.map((q) => q.area));
  log(`n = ${n}, corpus = ${ids.length}, H = ${design.H}, stratified = ${design.stratified}`);

  // ---- ranks and per-query metrics
  const pq = {};
  const notRun = [];
  for (const variant of VARIANTS) {
    pq[variant] = {};
    for (const index of INDEXES) {
      const file = path.join(inDir, 'scores', `${variant}__${index}.tsv.gz`);
      if (!fs.existsSync(file)) { notRun.push(`${variant}__${index}`); pq[variant][index] = null; continue; }
      pq[variant][index] = readScoreFile(file, variant, inputs);
      log(`read ${variant}__${index} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
    }
  }

  fs.mkdirSync(outDir, { recursive: true });
  {
    const head = ['qid', 'language', 'variant', 'index', 'g', 'm', 'b', 'not_retrieved'];
    for (const mt of METRICS) for (const ver of VERSIONS) head.push(`${mt}_${ver}`);
    const chunks = [head.join('\t') + '\n'];
    for (const index of INDEXES) for (const variant of VARIANTS) {
      const st = pq[variant][index];
      if (!st) continue;
      for (let row = 0; row < n * 4; row++) {
        const f = [questions[row >> 2].qid, LANGS[row & 3], variant, index, st.g[row], st.m[row], st.b[row], st.nr[row]];
        for (const mt of METRICS) for (const ver of VERSIONS) f.push(st.metrics[mt][ver][row].toFixed(12));
        chunks.push(f.join('\t') + '\n');
      }
    }
    fs.writeFileSync(path.join(outDir, 'per_query.tsv'), chunks.join(''));
  }

  const has = (variant, index) => !!pq[variant][index];
  const vec = (variant, index, metric, version, lang, keep = null) => {
    const src = pq[variant][index].metrics[metric][version];
    const li = LANGS.indexOf(lang);
    const qs = keep || Array.from({ length: n }, (_, i) => i);
    const o = new Float64Array(qs.length);
    for (let k = 0; k < qs.length; k++) o[k] = src[qs[k] * 4 + li];
    return o;
  };

  // ---- bootstrap samples (one stream, used everywhere except S9)
  const boot = { idx: makeBootIndex(design), B: B_SAMPLES };
  log(`bootstrap index stream ready (${((Date.now() - t0) / 1000).toFixed(1)} s)`);

  const NR = (missing) => ({ status: 'not run', missing });
  const designOut = (d) => ({
    n: d.n, areas_used: d.stratified, H: d.H,
    area_numbers: d.stratified ? d.areas.map((a) => a.area_number) : null,
    n_h: d.stratified ? d.areas.map((a) => a.n_h) : [d.n],
  });
  const nnFile = path.join(inDir, 'near_neighbours.txt');
  const nnLines = fs.existsSync(nnFile) ? readLines(nnFile).filter((l) => l.length > 0) : null;
  const notes = [];
  if (ids.length !== 8952) notes.push(`the corpus has ${ids.length} documents, not 8,952`);

  const results = {
    meta: {
      specification: 'IR-010 Tier 1 statistical specification v1.0',
      implementation: 'second implementation, JavaScript (Node), analysis/js/analyse.mjs',
      B: B_SAMPLES, language_order: LANGS, variants: VARIANTS, indexes: INDEXES,
    },
    inputs: {
      n_questions: n, n_documents: ids.length, not_run: [...INDEXES.flatMap((ix) => VARIANTS.filter((v) => !pq[v][ix]).map((v) => `${v}__${ix}`))],
      negative_zero_scores: VARIANTS.reduce((t, v) => t + INDEXES.reduce((u, ix) => u + (pq[v][ix] ? pq[v][ix].negZero : 0), 0), 0),
      near_neighbour_set_size: nnLines ? nnLines.length : null,
      covariates_present: fs.existsSync(path.join(inDir, 'covariates.tsv')),
      notes,
    },
    design: {
      ...designOut(design),
      note: design.stratified ? null : 'an area has fewer than 2 frozen questions: all questions are treated as one area (H = 1)',
    },
  };
  const secondary = {};

  // Sections 5.2 and 5.3 on a pair (variant, index, metric, version): internal objects per language.
  const section5 = (specB, specG, keepDstar = false) => {
    const [vB, iB, mtB, verB] = specB;
    const [vG, iG, mtG, verG] = specG;
    if (!has(vB, iB) || !has(vG, iG)) return null;
    const out = {};
    for (const lang of LANGS) {
      const d = sub(vec(vB, iB, mtB, verB, lang), vec(vG, iG, mtG, verG, lang));
      out[lang] = studentised(d, design, boot, { keepDstar });
      out[lang]._d = d;
    }
    applyHolm(LANGS.map((l) => out[l]));
    return out;
  };
  const byLang = (o, f) => Object.fromEntries(LANGS.map((l) => [l, f(o[l], l)]));
  const MISSING_PRIMARY = 'BIO-Q8 or GEN-Q8 on index TA was not run';

  // ---- primary
  const primary = section5(['BIO-Q8', 'TA', 'rr10', 'expected'], ['GEN-Q8', 'TA', 'rr10', 'expected'], true);
  const primaryRun = primary !== null;
  if (!primaryRun) {
    results.primary = NR(MISSING_PRIMARY + ': the primary analysis is not run; no family and no formal outcome');
  } else {
    results.primary = {
      status: 'ok', comparison: 'BIO-Q8 minus GEN-Q8', metric: 'rr10', version: 'expected', index: 'TA',
      by_language: byLang(primary, toTest),
      tables: byLang(primary, (r, lang) => tables55(r._d, r.estimate, {
        expB: vec('BIO-Q8', 'TA', 'hit10', 'expected', lang), expG: vec('GEN-Q8', 'TA', 'hit10', 'expected', lang),
        bestB: vec('BIO-Q8', 'TA', 'hit10', 'best', lang), bestG: vec('GEN-Q8', 'TA', 'hit10', 'best', lang),
        worstB: vec('BIO-Q8', 'TA', 'hit10', 'worst', lang), worstG: vec('GEN-Q8', 'TA', 'hit10', 'worst', lang),
      })),
    };
  }
  log(`primary done (${((Date.now() - t0) / 1000).toFixed(1)} s)`);

  // ---- S1
  if (!primaryRun) secondary.S1 = NR(MISSING_PRIMARY);
  else {
    const raw = {};
    const list = [];
    for (const k of ['hit1', 'hit5', 'hit10']) {
      raw[k] = {};
      for (const lang of LANGS) {
        const d = sub(vec('BIO-Q8', 'TA', k, 'expected', lang), vec('GEN-Q8', 'TA', k, 'expected', lang));
        raw[k][lang] = studentised(d, design, boot);
        list.push(raw[k][lang]);
      }
    }
    applyHolm(list);
    secondary.S1 = { status: 'ok', by_metric: Object.fromEntries(Object.keys(raw).map((k) => [k, byLang(raw[k], toTest)])) };
  }

  // ---- S3
  if (!has('BIO-Q8', 'TA')) secondary.S3 = NR('BIO-Q8 on index TA was not run');
  else {
    const raw = {};
    const list = [];
    for (const other of ['BM25', 'E5', 'BGE']) {
      if (!has(other, 'TA')) { raw[other] = null; continue; }
      raw[other] = {};
      for (const lang of LANGS) {
        const d = sub(vec('BIO-Q8', 'TA', 'rr10', 'expected', lang), vec(other, 'TA', 'rr10', 'expected', lang));
        raw[other][lang] = studentised(d, design, boot);
        list.push(raw[other][lang]);
      }
    }
    if (list.length) applyHolm(list);
    secondary.S3 = { status: 'ok', by_system: Object.fromEntries(Object.keys(raw).map((k) => [k, raw[k] ? byLang(raw[k], toTest) : { status: 'not run' }])) };
  }

  // ---- S4
  {
    const a4 = section5(['BIO-BF16', 'TA', 'rr10', 'expected'], ['GEN-BF16', 'TA', 'rr10', 'expected']);
    const a = a4 ? { status: 'ok', by_language: byLang(a4, toTest) } : NR('BIO-BF16 or GEN-BF16 on index TA was not run');
    const b = {}, c = {};
    for (const file of ['GEN', 'BIO']) {
      if (!has(`${file}-BF16`, 'TA') || !has(`${file}-Q8`, 'TA')) {
        const missing = `${file}-BF16 or ${file}-Q8 on index TA was not run`;
        b[file] = { status: 'not computable', missing };
        c[file] = { status: 'not computable', missing };
        continue;
      }
      b[file] = { status: 'ok', by_language: {} };
      c[file] = { status: 'ok', by_language: {} };
      for (const lang of LANGS) {
        const d = sub(vec(`${file}-BF16`, 'TA', 'rr10', 'expected', lang), vec(`${file}-Q8`, 'TA', 'rr10', 'expected', lang));
        b[file].by_language[lang] = toInterval(studentised(d, design, boot, { test: false }));
        const sF = pq[`${file}-BF16`].TA, sQ = pq[`${file}-Q8`].TA;
        const li = LANGS.indexOf(lang);
        let nDiff = 0, nTop = 0;
        const abs = [];
        for (let i = 0; i < n; i++) {
          const r = i * 4 + li;
          if (sF.g[r] !== sQ.g[r]) nDiff++;
          if ((sF.g[r] + 1 <= 10) !== (sQ.g[r] + 1 <= 10)) nTop++;
          abs.push(Math.abs(sF.g[r] - sQ.g[r]));
        }
        abs.sort((x, y) => x - y);
        const median = n % 2 ? abs[(n - 1) / 2] : (abs[n / 2 - 1] + abs[n / 2]) / 2;
        c[file].by_language[lang] = {
          n, n_g_differs: nDiff, n_top_ten_differs: nTop,
          abs_change_g_min: abs[0], abs_change_g_median: median, abs_change_g_max: abs[n - 1],
        };
      }
    }
    secondary.S4 = { a, b, c };
  }

  // ---- S5
  {
    const r = section5(['BIO-Q8', 'A', 'rr10', 'expected'], ['GEN-Q8', 'A', 'rr10', 'expected']);
    secondary.S5 = r ? { status: 'ok', by_language: byLang(r, toTest) } : NR('BIO-Q8 or GEN-Q8 on index A was not run');
  }

  // ---- S6
  {
    const tie = {};
    for (const index of INDEXES) {
      tie[index] = {};
      for (const variant of VARIANTS) {
        const st = pq[variant][index];
        tie[index][variant] = st ? Object.fromEntries(LANGS.map((lang, li) => [lang, tieCounts(st, n, li)])) : { status: 'not run' };
      }
    }
    if (!primaryRun) secondary.S6 = { ...NR(MISSING_PRIMARY), tie_counts: tie };
    else {
      const byVersion = {};
      for (const ver of ['identifier', 'best', 'worst']) {
        byVersion[ver] = byLang(section5(['BIO-Q8', 'TA', 'rr10', ver], ['GEN-Q8', 'TA', 'rr10', ver]), toTest);
      }
      const bounds = {};
      for (const lang of LANGS) {
        bounds[lang] = {
          lower: estimate(sub(vec('BIO-Q8', 'TA', 'rr10', 'worst', lang), vec('GEN-Q8', 'TA', 'rr10', 'best', lang)), design).D,
          upper: estimate(sub(vec('BIO-Q8', 'TA', 'rr10', 'best', lang), vec('GEN-Q8', 'TA', 'rr10', 'worst', lang)), design).D,
        };
      }
      secondary.S6 = { status: 'ok', by_version: byVersion, bounds, tie_counts: tie };
    }
  }

  // ---- S7
  {
    const r = section5(['BIO-Q8', 'TA', 'rruncut', 'expected'], ['GEN-Q8', 'TA', 'rruncut', 'expected']);
    secondary.S7 = r ? { status: 'ok', by_language: byLang(r, toTest) } : NR(MISSING_PRIMARY);
  }
  log(`S1 to S7 done (${((Date.now() - t0) / 1000).toFixed(1)} s)`);

  // ---- S8
  {
    const absolute = {}, enMinus = {};
    const labels = { rr10: 'mrr10', hit1: 'recall1', hit5: 'recall5', hit10: 'recall10' };
    for (const variant of VARIANTS) {
      if (!has(variant, 'TA')) { absolute[variant] = { status: 'not run' }; enMinus[variant] = { status: 'not run' }; continue; }
      absolute[variant] = {}; enMinus[variant] = {};
      for (const mt of Object.keys(labels)) {
        const a = absolute[variant][labels[mt]] = {};
        const e = enMinus[variant][labels[mt]] = {};
        const en = vec(variant, 'TA', mt, 'expected', 'EN');
        for (const lang of LANGS) {
          const x = vec(variant, 'TA', mt, 'expected', lang);
          a[lang] = toInterval(studentised(x, design, boot, { test: false }));
          if (lang !== 'EN') e[lang] = toInterval(studentised(sub(en, x), design, boot, { test: false }));
        }
      }
    }
    secondary.S8 = { absolute, en_minus: enMinus };
  }
  log(`S8 done (${((Date.now() - t0) / 1000).toFixed(1)} s)`);

  // ---- S9
  if (!primaryRun) secondary.S9 = NR(MISSING_PRIMARY);
  else if (!nnLines) secondary.S9 = NR('near_neighbours.txt is absent');
  else {
    const qidIndex = new Map(questions.map((q, i) => [q.qid, i]));
    for (const q of nnLines) if (!qidIndex.has(q)) throw new Error(`near_neighbours.txt: unknown qid ${q}`);
    const drop = new Set(nnLines.map((q) => qidIndex.get(q)));
    const keep = [];
    for (let i = 0; i < n; i++) if (!drop.has(i)) keep.push(i);
    const out = {
      status: 'ok', set_size: nnLines.length, expected_set_size: Math.ceil(n / 10),
      set_size_ok: nnLines.length === Math.ceil(n / 10), n_excluded: drop.size,
      excluded_qids: questions.filter((q, i) => drop.has(i)).map((q) => q.qid),
    };
    if (keep.length < 2) out.status = 'not computable';
    else {
      const d9 = makeDesign(keep.map((i) => questions[i].area));
      out.design = designOut(d9);
      const boot9 = { idx: makeBootIndex(d9), B: B_SAMPLES };
      out.by_language = {};
      for (const lang of LANGS) {
        const d = sub(vec('BIO-Q8', 'TA', 'rr10', 'expected', lang, keep), vec('GEN-Q8', 'TA', 'rr10', 'expected', lang, keep));
        out.by_language[lang] = toInterval(studentised(d, d9, boot9, { test: false }));
      }
    }
    secondary.S9 = out;
  }
  log(`S9 done (${((Date.now() - t0) / 1000).toFixed(1)} s)`);

  // ---- S10 and S11
  if (!primaryRun) {
    secondary.S10 = NR('the primary analysis was not run');
    secondary.S11 = NR('the primary analysis was not run');
  } else {
    const s10 = {}, s11 = {};
    LANGS.forEach((lang, li) => {
      const pr = primary[lang];
      const d = pr._d;
      const sf = signFlipTest(d, design, makeSigns(SEED_SIGN_S10 + BigInt(li), n));
      const o = { sign_flip: sf };
      if (pr.status === 'ok') {
        const ds = pr._dstarSorted;
        const lo = ds[2500 - 1], hi = ds[97500 - 1];
        o.percentile = { status: 'ok', lower: lo, upper: hi, excludes_zero: intervalExcludesZero(lo, hi) };
        o.bca = bcaInterval(d, design, pr.estimate, ds);
        o.primary_excludes_zero = intervalExcludesZero(pr.ci_lo, pr.ci_hi);
        const others = [sf.excludes_zero, o.percentile.excludes_zero, o.bca.excludes_zero].filter((v) => v !== null);
        o.any_disagreement = others.some((v) => v !== o.primary_excludes_zero);
      } else {
        const st = 'not computable: the primary test has V = 0';
        o.percentile = { status: st, lower: 'not computable', upper: 'not computable', excludes_zero: null };
        o.bca = {
          status: st, n_below: null, n_near_ties: null, z0: null, a: null, level_lower: null, level_upper: null,
          pos_lower: null, pos_upper: null, lower: 'not computable', upper: 'not computable', excludes_zero: null,
        };
        o.primary_excludes_zero = pr.status === 'not_computable' ? null : false;
        o.any_disagreement = null; // rulings 15 and 22
      }
      s10[lang] = o;
      const h = hoeffding(pr.estimate, design.sumW2);
      s11[lang] = { lower: h.lower, upper: h.upper, p_h: h.p_h, excludes_zero: h.excludes_zero };
    });
    secondary.S10 = { status: 'ok', by_language: s10 };
    secondary.S11 = { status: 'ok', sum_w2: design.sumW2, half_width: Math.sqrt(2 * LN40 * design.sumW2), by_language: s11 };
  }

  // ---- S2 (section 7)
  if (!primaryRun) secondary.S2 = NR('the primary analysis was not run');
  else {
    const dd = Object.fromEntries(LANGS.map((l) => [l, primary[l]._d]));
    const c1 = sub(dd['HI-DEV'], dd.EN);
    const c2 = sub(dd['HI-ROM'], dd['HI-DEV']);
    const c3 = sub(dd.HINGLISH, dd['HI-ROM']);
    const c4 = sub(dd.HINGLISH, dd.EN);
    const joint = jointTest([c1, c2, c3], design, makeSigns(SEED_SIGN_INTERACTION, n));
    const raw = [c1, c2, c3].map((c) => studentised(c, design, boot));
    applyHolm(raw);
    secondary.S2 = {
      status: 'ok', joint,
      contrasts: {
        c1: toTest(raw[0]), c2: toTest(raw[1]), c3: toTest(raw[2]),
        c4: toInterval(studentised(c4, design, boot, { test: false })),
      },
    };
  }

  results.secondary = Object.fromEntries(['S1', 'S2', 'S3', 'S4', 'S5', 'S6', 'S7', 'S8', 'S9', 'S10', 'S11'].map((k) => [k, secondary[k]]));
  results.meta.run_seconds = (Date.now() - t0) / 1000;
  fs.writeFileSync(path.join(outDir, 'results.json'), JSON.stringify(results, jsonReplacer, 1) + '\n');
  log(`done in ${results.meta.run_seconds.toFixed(1)} s`);
  return results;
}

const isMain = process.argv[1] && fs.realpathSync(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  if (process.argv.length !== 4) {
    console.error('usage: node analyse.mjs <input_dir> <output_dir>');
    process.exit(2);
  }
  if (!checkSplitMix64()) {
    console.error('SplitMix64 check values of section 13 failed: abort');
    process.exit(1);
  }
  runAnalysis(process.argv[2], process.argv[3], (m) => console.error(m));
}
