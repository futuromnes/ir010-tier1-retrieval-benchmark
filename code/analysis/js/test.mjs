// Plain assertions on hand-checkable cases. Run: node test.mjs
import assert from 'node:assert/strict';
import {
  SplitMix64, checkSplitMix64, makeBootIndex, makeSigns, metricsFromGMB, rankFromScores,
  makeDesign, estimate, studentised, holm, topTenTable, tables55, hoeffding,
  symEigen3, pseudoInverse3, jointTest, normalCdf, normalInv, signFlipTest, jackknife, bcaInterval,
  tieCounts, intervalExcludesZero, toTest, toInterval,
} from './analyse.mjs';

let nTests = 0;
function test(name, fn) { fn(); nTests++; console.log('ok   ' + name); }
const close = (a, b, tol = 1e-12) => assert.ok(Math.abs(a - b) <= tol, `${a} vs ${b}`);

test('SplitMix64 check values (section 13)', () => {
  const g0 = new SplitMix64(0n);
  assert.equal(g0.next(), 16294208416658607535n);
  assert.equal(g0.next(), 7960286522194355700n);
  assert.equal(g0.next(), 487617019471545679n);
  const g1 = new SplitMix64(20261220n);
  assert.equal(g1.next(), 12676541181996909684n);
  assert.equal(g1.next(), 7850112793793514625n);
  assert.equal(g1.next(), 6678593452372236451n);
  assert.ok(checkSplitMix64());
});

test('g, m, b from written scores; identifiers compared as integers', () => {
  // target is column 2 (W50). Scores as text.
  const ids = ['W9', 'W100', 'W50', 'W7', 'W51', 'W1000'].map((s) => BigInt(s.slice(1)));
  const f = ['0.900000', '0.500000', '0.500000', '0.500000', '0.500000', '0.100000'];
  const r = rankFromScores(f, 2, ids);
  assert.deepEqual([r.g, r.m, r.b], [1, 3, 1]); // W7 is the only tied id below 50 (W100 > W50 as integers)
  // scores are equal when the parsed numbers are equal (section 2)
  const r2 = rankFromScores(['0.5', '0.500000', '0.500000'], 1, [1n, 2n, 3n]);
  assert.deepEqual([r2.g, r2.m, r2.b], [0, 2, 1]);
  const r3 = rankFromScores(['-0.000000', '0.000000', '0.000001', '-0.000001'], 1, [5n, 9n, 1n, 2n]);
  assert.deepEqual([r3.g, r3.m, r3.b, r3.s], [1, 1, 1, 0]);
  assert.throws(() => rankFromScores(['nan', '0.1'], 1, [1n, 2n]));
});

test('four tie versions; tie across ranks 10 and 11', () => {
  const m = metricsFromGMB(9, 1, 1);
  close(m.rr10.expected, 0.05);
  close(m.hit10.expected, 0.5);
  close(m.rr10.best, 0.1); close(m.rr10.worst, 0); close(m.rr10.identifier, 0);
  assert.equal(m.hit10.best, 1); assert.equal(m.hit10.worst, 0); assert.equal(m.hit10.identifier, 0);
  close(m.rruncut.expected, (1 / 10 + 1 / 11) / 2);
  close(m.rruncut.identifier, 1 / 11);
  // no tie, rank 1
  const a = metricsFromGMB(0, 0, 0);
  for (const k of ['rr10', 'hit1', 'hit5', 'hit10', 'rruncut']) for (const v of ['expected', 'identifier', 'best', 'worst']) assert.equal(a[k][v], 1);
  // ranks 1..4 tied, b = 2 -> identifier rank 3
  const t = metricsFromGMB(0, 3, 2);
  close(t.rr10.expected, (1 + 1 / 2 + 1 / 3 + 1 / 4) / 4);
  close(t.rr10.identifier, 1 / 3);
  close(t.hit1.expected, 0.25); assert.equal(t.hit5.expected, 1);
  // ranks 4..7: Hit@5 expected 2/4
  close(metricsFromGMB(3, 3, 0).hit5.expected, 0.5);
  // rank 11: cut metric 0, uncut 1/11
  const u = metricsFromGMB(10, 0, 0);
  assert.equal(u.rr10.expected, 0); close(u.rruncut.expected, 1 / 11);
});

test('BM25 zero rule: every metric 0 under every tie rule', () => {
  const z = metricsFromGMB(0, 40, 3, true);
  for (const k of Object.keys(z)) for (const v of Object.keys(z[k])) assert.equal(z[k][v], 0);
});

test('estimate and variance (section 1), uneven areas', () => {
  // areas 20: [1,3]; 10: [0,0,6]. Area order ascending: 10 then 20.
  const d = makeDesign([20, 10, 10, 20, 10]);
  assert.equal(d.H, 2);
  assert.deepEqual(d.groups, [[1, 2, 4], [0, 3]]);
  const x = Float64Array.from([1, 0, 0, 3, 6]);
  const e = estimate(x, d);
  close(e.D, (2 + 2) / 2);
  close(e.V, (12 / 3 + 2 / 2) / 4); // s2 = 12 (n 3), s2 = 2 (n 2)
  close(d.w[0], 1 / 4); close(d.w[1], 1 / 6);
  // an area with one question: everything is one area
  const d1 = makeDesign([1, 1, 2]);
  assert.equal(d1.H, 1); assert.equal(d1.stratified, false);
  close(estimate(Float64Array.from([1, 2, 6]), d1).D, 3);
  close(estimate(Float64Array.from([1, 2, 6]), d1).V, 7 / 3);
});

test('Holm: plain, tied p-values, non-computable member', () => {
  const a = holm([0.01, 0.04, 0.03, 0.005]);
  [0.03, 0.06, 0.06, 0.02].forEach((v, k) => close(a[k], v));
  const b = holm([0.02, 0.02, 0.02, 0.5]);
  [0.08, 0.08, 0.08, 0.5].forEach((v, k) => close(b[k], v));
  // a not-computable member stays in the family of four with p = 1
  const c = holm([0.012, 1, 0.3, 0.3]);
  [0.048, 1, 0.9, 0.9].forEach((v, k) => close(c[k], v));
  assert.ok(c[0] < 0.05);
  const d = holm([0.013, 1, 0.3, 0.3]);
  assert.ok(!(d[0] < 0.05)); // 0.052: the family is not made smaller
  // capped at 1 and monotone
  [1, 1, 1, 1].forEach((v, k) => close(holm([0.6, 0.3, 0.9, 0.4])[k], v));
  // family of 12
  const e = holm([0.001, ...Array(11).fill(0.5)]);
  close(e[0], 0.012); close(e[5], 1);
});

test('bootstrap index stream: within-area draws, deterministic', () => {
  const d = makeDesign([5, 5, 5, 7, 7, 7, 7]);
  const idx = makeBootIndex(d, 20261220n, 50);
  assert.equal(idx.length, 350);
  for (let s = 0; s < 50; s++) {
    for (let k = 0; k < 3; k++) assert.ok(idx[s * 7 + k] <= 2);
    for (let k = 3; k < 7; k++) assert.ok(idx[s * 7 + k] >= 3);
  }
  // first draw: first output mod 3
  assert.equal(idx[0], Number(12676541181996909684n % 3n));
  assert.equal(idx[1], Number(7850112793793514625n % 3n));
});

test('sign vectors: bit i-1 of the right output, bit 1 means +1', () => {
  const s = makeSigns(0n, 70, 2);
  const g = new SplitMix64(0n);
  const o = [g.next(), g.next(), g.next(), g.next()];
  for (let i = 0; i < 70; i++) {
    const bit = (o[Math.floor(i / 64)] >> BigInt(i % 64)) & 1n;
    assert.equal(s[i], bit === 1n ? 1 : -1);
    const bit2 = (o[2 + Math.floor(i / 64)] >> BigInt(i % 64)) & 1n;
    assert.equal(s[70 + i], bit2 === 1n ? 1 : -1);
  }
});

test('degenerate cases of 5.2 step 5', () => {
  const d = makeDesign([1, 1, 1, 2, 2, 2]);
  const boot = { idx: makeBootIndex(d, 20261220n, 99999), B: 99999 };
  const z = studentised(new Float64Array(6), d, boot);
  assert.equal(z.status, 'degenerate_zero'); assert.equal(z.p, 1); assert.equal(z.ci_lo, 0); assert.equal(z.ci_hi, 0);
  // cancel exactly across areas with no spread within: V = 0 and D = 0
  const c = studentised(Float64Array.from([0.5, 0.5, 0.5, -0.5, -0.5, -0.5]), d, boot);
  assert.equal(c.status, 'degenerate_zero'); assert.equal(c.p, 1);
  // no variation within areas, D not 0
  const nc = studentised(Float64Array.from([0.5, 0.5, 0.5, 0, 0, 0]), d, boot);
  assert.equal(nc.status, 'not_computable'); assert.equal(nc.p_for_holm, 1); assert.equal(nc.ci_lo, 'not computable');
  assert.deepEqual(nc.raw_differences, [0.5, 0.5, 0.5, 0, 0, 0]);
  close(nc.estimate, 0.25);
  // a value of 1/3 repeated: the variance must be exactly 0 despite rounding in the mean
  const third = studentised(new Float64Array(6).fill(1 / 3), d, boot);
  assert.equal(third.status, 'not_computable');
  // ordinary case: V* = 0 samples give infinite t*, and p is a valid number
  const o = studentised(Float64Array.from([1, 0, 0, 0, 0, 0]), d, boot);
  assert.equal(o.status, 'ok'); assert.ok(o.n_samples_variance_zero > 0);
  assert.ok(o.p > 0 && o.p <= 1);
  assert.equal(o.n_tstar_ge_t + o.n_tstar_le_t >= 99999, true);
  assert.equal(o.q_lo, -Infinity); assert.equal(o.ci_hi, 'unbounded');
});

test('top-ten table of 5.5: fractional hits add up to n', () => {
  const hB = [1, 0.5, 0, 1, 0.25, 0];
  const hG = [1, 0.5, 0, 0, 1, 1 / 3];
  const t = topTenTable(hB, hG);
  close(t.both, 1 + 0.25 + 0.25);
  close(t.bio_only, 0.25 + 1);
  close(t.gen_only, 0.25 + 0.75 + 1 / 3);
  close(t.neither, 0.25 + 1 + 2 / 3);
  close(t.both + t.bio_only + t.gen_only + t.neither, 6);
  const d = [0, 0.6, -0.5, 0.5, -0.7, 0];
  const tb = tables55(d, 0.1, { expB: hB, expG: hG, bestB: [1, 1, 0, 1, 1, 0], bestG: [1, 1, 0, 0, 1, 1], worstB: [1, 0, 0, 1, 0, 0], worstG: [1, 0, 0, 0, 1, 0] });
  assert.equal(tb.n, 6);
  assert.equal(tb.top_ten.n_fractional, 3);
  assert.deepEqual(tb.size_counts, { 'below_minus_0.5': 1, 'minus_0.5_to_below_0': 1, exactly_0: 2, 'above_0_to_0.5': 1, 'above_0.5': 1 });
  assert.deepEqual(tb.top_ten.best, { both: 3, bio_only: 1, gen_only: 1, neither: 1 });
  assert.deepEqual(tb.top_ten.worst, { both: 1, bio_only: 1, gen_only: 1, neither: 3 });
  assert.equal(tb.rare_event.k, 2); // -0.5 and -0.7 against D > 0
  assert.equal(tb.found_vs_reordered.n_both_in_top_ten_and_d_nonzero, 0);
  close(tb.found_vs_reordered.expected_exactly_one_in_top_ten, tb.top_ten.expected.bio_only + tb.top_ten.expected.gen_only);
});

test('Hoeffding half-width, 15 areas of 10', () => {
  const areas = [];
  for (let h = 0; h < 15; h++) for (let k = 0; k < 10; k++) areas.push(100 + h);
  const d = makeDesign(areas);
  close(d.sumW2, 1 / 150, 1e-15);
  const h = hoeffding(0.1, d.sumW2);
  assert.equal(h.half_width.toFixed(6), '0.221777');
  close(h.lower, 0.1 - h.half_width); close(h.upper, 0.1 + h.half_width);
  assert.equal(h.excludes_zero, false);
  close(h.p_h, Math.min(1, 2 * Math.exp(-0.01 * 150 / 2)));
  const big = hoeffding(0.9, d.sumW2);
  assert.equal(big.upper, 1); assert.equal(big.excludes_zero, true);
});

test('section 7 pseudo-inverse, rank-deficient', () => {
  const p1 = pseudoInverse3([[2, 0, 0], [0, 0, 0], [0, 0, 0]]);
  assert.equal(p1.rank, 1); close(p1.pinv[0][0], 0.5); close(p1.pinv[1][1], 0); close(p1.pinv[2][2], 0);
  const A = [[1, 1, 0], [1, 1, 0], [0, 0, 4]];
  const p2 = pseudoInverse3(A);
  assert.equal(p2.rank, 2);
  const want = [[0.25, 0.25, 0], [0.25, 0.25, 0], [0, 0, 0.25]];
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) close(p2.pinv[r][c], want[r][c]);
  close(p2.eigenvalues[0], 4); close(p2.eigenvalues[1], 2);
  assert.equal(p2.eigenvalues[2], 0); // treated as zero, written as 0 (ruling 4)
  // Moore-Penrose identities on a rank 2 matrix built from two vectors
  const u = [1, 2, 3], v = [2, -1, 0.5];
  const M = [0, 1, 2].map((r) => [0, 1, 2].map((c) => u[r] * u[c] + v[r] * v[c]));
  const { pinv, rank } = pseudoInverse3(M);
  assert.equal(rank, 2);
  const mul = (X, Y) => X.map((row) => [0, 1, 2].map((c) => row[0] * Y[0][c] + row[1] * Y[1][c] + row[2] * Y[2][c]));
  const MPM = mul(mul(M, pinv), M), PMP = mul(mul(pinv, M), pinv);
  for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) { close(MPM[r][c], M[r][c], 1e-10); close(PMP[r][c], pinv[r][c], 1e-10); }
  // full rank: ordinary inverse
  const F = pseudoInverse3([[2, 1, 0], [1, 2, 0], [0, 0, 1]]);
  close(F.pinv[0][0], 2 / 3); close(F.pinv[0][1], -1 / 3); close(F.pinv[2][2], 1);
  const eg = symEigen3([[2, 1, 0], [1, 2, 0], [0, 0, 1]]).map((e) => e.value);
  close(eg[0], 3); close(eg[1], 1); close(eg[2], 1);
});

test('joint test: zero matrix gives p = 1; rank-deficient contrasts run', () => {
  const d = makeDesign([1, 1, 1, 2, 2, 2]);
  const signs = makeSigns(20261227n, 6, 99999);
  const zero = new Float64Array(6);
  const jz = jointTest([zero, zero, zero], d, signs);
  assert.equal(jz.p, 1); assert.equal(jz.status, 'S0 is the zero matrix'); assert.equal(jz.rank, 0); assert.equal(jz.W, null);
  const c1 = Float64Array.from([0.5, -0.2, 0, 0.1, 0, 0.3]);
  const j = jointTest([c1, zero, c1], d, signs); // c3 = c1, c2 = 0: rank 1
  assert.equal(j.rank, 1);
  // with rank 1, W = cbar1^2 / sum(w^2 c1^2), unchanged in size by sign flips of all
  const w = 1 / 6;
  const cb = c1.reduce((s, v) => s + w * v, 0);
  const ss = c1.reduce((s, v) => s + w * w * v * v, 0);
  close(j.W, cb * cb / ss, 1e-9);
  assert.ok(j.p > 0 && j.p <= 1);
  // equivalent to the scalar sign-flip test on c1 with the same signs
  const sf = signFlipTest(c1, d, signs);
  assert.equal(sf.n_ge, j.n_ge);
  // near-tie counts (ruling 3): every flip of all signs together gives |T*| = |T|
  assert.ok(sf.n_near_ties >= 1);
  assert.ok(j.n_near_ties >= 1);
  assert.ok(sf.n_near_ties <= sf.n_ge);
  assert.equal(typeof sf.excludes_zero, 'boolean');
});

test('normal functions', () => {
  close(normalCdf(0), 0.5, 1e-15);
  close(normalCdf(1.959963984540054), 0.975, 1e-14);
  close(normalCdf(-3.5), 2.326290790355250e-4, 1e-15);
  close(normalCdf(-1), 0.158655253931457, 1e-14);
  close(normalInv(0.975), 1.959963984540054, 1e-12);
  close(normalInv(0.5), 0, 1e-15);
  close(normalInv(1e-5), -4.264890793922825, 1e-10);
  for (const p of [0.00001, 0.01, 0.2, 0.5, 0.77, 0.99999]) close(normalCdf(normalInv(p)), p, 1e-13);
});

test('jackknife and BCa: not-computable conditions', () => {
  const d = makeDesign([1, 1, 2, 2]);
  const x = Float64Array.from([1, 3, 2, 6]);
  const J = jackknife(x, d);
  close(J[0], (3 + 4) / 2); close(J[3], (2 + 2) / 2);
  const sorted = Float64Array.from({ length: 99999 }, (_, k) => k / 99999);
  const s0 = bcaInterval(x, d, -1, sorted);
  assert.equal(s0.status, 'not computable: share of D* below D is 0 or 1');
  assert.equal(s0.z0, null); assert.equal(s0.lower, 'not computable'); assert.equal(s0.excludes_zero, null);
  assert.equal(bcaInterval(x, d, 2, sorted).status, 'not computable: share of D* below D is 0 or 1');
  const jk = bcaInterval(Float64Array.from([1, 1, 1, 1]), d, 0.5, sorted);
  assert.equal(jk.status, 'not computable: jackknife denominator is 0');
  assert.equal(typeof jk.z0, 'number'); assert.equal(jk.a, null); assert.equal(jk.pos_lower, null);
  const ok = bcaInterval(Float64Array.from([1, 3, 2, 4]), d, 0.5, sorted); // symmetric: a = 0
  assert.equal(ok.status, 'ok'); close(ok.a, 0, 1e-12);
  assert.ok(ok.lower < 0.5 && ok.upper > 0.5);
  assert.equal(ok.excludes_zero, true);
  assert.ok(Number.isInteger(ok.pos_lower) && ok.pos_lower >= 1 && ok.pos_upper <= 99999);
});

test('tie counts a, b, c (ruling 7), not-retrieved left out', () => {
  // six queries of one language; rows are i * 4 + li with li = 0
  const g = [0, 3, 9, 10, 9, 2], m = [0, 2, 1, 4, 0, 30], nr = [0, 0, 0, 0, 0, 1];
  const st = { g: new Int32Array(24), m: new Int32Array(24), nr: new Uint8Array(24) };
  g.forEach((v, i) => { st.g[i * 4] = v; st.m[i * 4] = m[i]; st.nr[i * 4] = nr[i]; });
  const c = tieCounts(st, 6, 0);
  assert.deepEqual(c, { n_not_retrieved: 1, n_any_tie: 3, n_tie_touches_top_ten: 2, n_tie_crosses_cutoff: 1 });
});

test('interval-only analyses with V = 0: estimate to estimate, "no variation" (ruling 11)', () => {
  const d = makeDesign([1, 1, 1, 2, 2, 2]);
  const boot = { idx: makeBootIndex(d, 20261220n, 99999), B: 99999 };
  const r = studentised(Float64Array.from([1, 1, 1, 0.5, 0.5, 0.5]), d, boot, { test: false });
  assert.equal(r.mark, 'no variation'); assert.equal(r.ci_lo, 0.75); assert.equal(r.ci_hi, 0.75);
  assert.equal(r.p, undefined);
  const z = studentised(new Float64Array(6), d, boot, { test: false });
  assert.equal(z.mark, 'no variation'); assert.equal(z.ci_lo, 0); assert.equal(z.ci_hi, 0);
  const o = studentised(Float64Array.from([1, 0, 0.5, 0.5, 0.2, 0.5]), d, boot, { test: false });
  assert.equal(o.status, 'ok'); assert.equal(o.p, undefined);
});

test('"excludes zero" (ruling 15)', () => {
  assert.equal(intervalExcludesZero(0.1, 0.3), true);
  assert.equal(intervalExcludesZero(-0.3, -0.1), true);
  assert.equal(intervalExcludesZero(-0.1, 0.3), false);
  assert.equal(intervalExcludesZero(0, 0.3), false);
  assert.equal(intervalExcludesZero(0.1, 'unbounded'), false);
  assert.equal(intervalExcludesZero('unbounded', -0.1), false);
  assert.equal(intervalExcludesZero('not computable', 'not computable'), null);
});

test('5.5 item 4: k is empty when D is exactly 0 (ruling 16)', () => {
  const h = [1, 0, 1];
  const tb = tables55([0.5, -0.5, 0], 0, { expB: h, expG: h, bestB: h, bestG: h, worstB: h, worstG: h });
  assert.equal(tb.rare_event.k, null);
  assert.equal(tb.rare_event['n_at_or_above_0.5'], 1); assert.equal(tb.rare_event['n_at_or_below_minus_0.5'], 1);
  assert.deepEqual(tb.size_counts, { 'below_minus_0.5': 0, 'minus_0.5_to_below_0': 1, exactly_0: 1, 'above_0_to_0.5': 1, 'above_0.5': 0 });
});

test('Holm over a family made of the contrasts that exist (ruling 9)', () => {
  const a = holm([0.01, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2, 0.2]);
  close(a[0], 0.08); close(a[1], 1);
});

test('D* against D within 1e-9 counts as equal (ruling 21)', () => {
  const d = makeDesign([1, 1, 2, 2]);
  const x = Float64Array.from([1, 3, 2, 4]);
  const sorted = new Float64Array(99999);
  // 40,000 clearly below, 10 just below within 1e-9, 10 just above within 1e-9, the rest clearly above
  for (let k = 0; k < 99999; k++) sorted[k] = k < 40000 ? 0.1 : k < 40010 ? 0.5 - 5e-10 : k < 40020 ? 0.5 + 5e-10 : 0.9;
  const r = bcaInterval(x, d, 0.5, sorted);
  assert.equal(r.n_below, 40000);
  assert.equal(r.n_near_ties, 20);
  // V* = 0 with D* within 1e-9 of D gives t* = 0: three equal values of 1/3 against D = 1/3
  const d1 = makeDesign([1, 1, 1, 1, 1, 1]);
  const boot = { idx: makeBootIndex(d1, 20261220n, 99999), B: 99999 };
  const y = Float64Array.from([0.1 + 0.2, 0.3, 0.3, 0.3, 0.3, 0.3 + 6e-10]); // D within 1e-9 of 0.3
  const o = studentised(y, d1, boot);
  assert.equal(o.status, 'ok');
  assert.ok(o.n_samples_variance_zero > 0);
  assert.ok(Number.isFinite(o.q_lo) && Number.isFinite(o.q_hi)); // V* = 0 samples are zeros, not infinities
});

test('schema objects: TEST and INTERVAL', () => {
  const d = makeDesign([1, 1, 1, 2, 2, 2]);
  const boot = { idx: makeBootIndex(d, 20261220n, 99999), B: 99999 };
  const keys = ['status', 'n', 'estimate', 'variance', 'se', 't', 'n_ge', 'n_le', 'n_near_ties', 'p', 'p_mc_se', 'p_for_holm',
    'q_lo', 'q_hi', 'ci_lower', 'ci_upper', 'n_zero_variance_samples', 'raw_values'].sort();
  const ok = toTest(studentised(Float64Array.from([1, 0, 0.5, 0.5, 0.2, 0.5]), d, boot));
  assert.deepEqual(Object.keys(ok).sort(), keys);
  assert.equal(ok.status, 'ok'); assert.equal(ok.raw_values, null); assert.equal(ok.n, 6);
  const dz = toTest(studentised(new Float64Array(6), d, boot));
  assert.deepEqual(Object.keys(dz).sort(), keys);
  assert.equal(dz.status, 'degenerate: V = 0 and D = 0');
  assert.deepEqual([dz.t, dz.n_ge, dz.n_le, dz.n_near_ties, dz.q_lo, dz.q_hi, dz.raw_values], [null, null, null, null, null, null, null]);
  assert.deepEqual([dz.p, dz.p_mc_se, dz.p_for_holm, dz.ci_lower, dz.ci_upper], [1, 0, 1, 0, 0]);
  const nc = toTest(studentised(Float64Array.from([0.5, 0.5, 0.5, 0, 0, 0]), d, boot));
  assert.deepEqual(Object.keys(nc).sort(), keys);
  assert.equal(nc.status, 'not computable: no variation within areas');
  assert.deepEqual([nc.p, nc.p_mc_se, nc.p_for_holm, nc.ci_lower, nc.ci_upper], [null, null, 1, 'not computable', 'not computable']);
  assert.deepEqual(nc.raw_values, [0.5, 0.5, 0.5, 0, 0, 0]);
  const ikeys = ['status', 'n', 'estimate', 'variance', 'se', 'q_lo', 'q_hi', 'ci_lower', 'ci_upper', 'n_zero_variance_samples'].sort();
  const iv = toInterval(studentised(Float64Array.from([1, 1, 1, 0.5, 0.5, 0.5]), d, boot, { test: false }));
  assert.deepEqual(Object.keys(iv).sort(), ikeys);
  assert.deepEqual([iv.status, iv.ci_lower, iv.ci_upper, iv.q_lo], ['no variation', 0.75, 0.75, null]);
  const io = toInterval(studentised(Float64Array.from([1, 0, 0.5, 0.5, 0.2, 0.5]), d, boot, { test: false }));
  assert.deepEqual(Object.keys(io).sort(), ikeys); assert.equal(io.status, 'ok');
});

test('t* within 1e-9 of t counts on both sides (ruling 30)', () => {
  const d = makeDesign([1, 1, 1, 2, 2, 2]);
  const boot = { idx: makeBootIndex(d, 20261220n, 99999), B: 99999 };
  for (const x of [[1, 0, 0.5, 0.5, 0.2, 0.5], [1, 0, 0, 0, 0, 0], [1 / 3, 0, 1 / 7, 0.5, 0.2, 1]]) {
    const r = studentised(Float64Array.from(x), d, boot);
    // every sample is on at least one side; near-ties are on both
    assert.equal(r.n_tstar_ge_t + r.n_tstar_le_t, 99999 + r.n_tstar_within_1e9_of_t);
  }
});

console.log(`\n${nTests} tests passed`);
