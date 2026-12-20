// Writes a made-up input set in the formats of section 15.
// Usage: node make_testdata.mjs <out_dir> [small|full]
//   small: 46 documents, 8 uneven areas, 37 questions (default)
//   full : 8,952 documents, 15 areas of 10 (for timing only)
// Nothing here comes from the study. Ties, BM25 zeros and uneven areas are built in.

import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

const outDir = process.argv[2];
const mode = process.argv[3] || 'small';
if (!outDir) { console.error('usage: node make_testdata.mjs <out_dir> [small|full]'); process.exit(2); }

// small deterministic generator (not the study's generator on purpose)
let seed = 12345;
function rnd() {
  seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
  return seed / 4294967296;
}

const LANGS = ['HINGLISH', 'HI-ROM', 'HI-DEV', 'EN'];
const VARIANTS = ['BM25', 'E5', 'BGE', 'GEN-Q8', 'GEN-BF16', 'BIO-Q8', 'BIO-BF16'];
const INDEXES = ['TA', 'A'];

const full = mode === 'full';
const N = full ? 8952 : 46;
const areaSizes = full
  ? Object.fromEntries(Array.from({ length: 15 }, (_, k) => [2700 + 3 * k, 10]))
  : { 2713: 6, 2705: 3, 2746: 5, 2730: 2, 2740: 7, 2724: 4, 2735: 5, 2728: 5 };

// corpus identifiers, not in numeric order
const idSet = new Set();
while (idSet.size < N) idSet.add(1000000 + Math.floor(rnd() * 900000000));
const ids = [...idSet].map((v) => 'W' + v);

// questions in a shuffled sampling order
const qAreas = [];
for (const [a, k] of Object.entries(areaSizes)) for (let j = 0; j < k; j++) qAreas.push(Number(a));
for (let i = qAreas.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [qAreas[i], qAreas[j]] = [qAreas[j], qAreas[i]]; }
const n = qAreas.length;
const targets = [];
const used = new Set();
while (targets.length < n) { const c = Math.floor(rnd() * N); if (!used.has(c)) { used.add(c); targets.push(c); } }

fs.mkdirSync(path.join(outDir, 'scores'), { recursive: true });
fs.writeFileSync(path.join(outDir, 'corpus_ids.txt'), ids.join('\n') + '\n');
fs.writeFileSync(path.join(outDir, 'questions.tsv'),
  'qid\tarea_number\ttarget_id\n' + qAreas.map((a, i) => `Q${String(i + 1).padStart(3, '0')}\t${a}\t${ids[targets[i]]}`).join('\n') + '\n');
const nn = [];
for (let i = 0; i < n && nn.length < Math.ceil(n / 10); i += 7) nn.push(`Q${String(i + 1).padStart(3, '0')}`);
for (let i = 1; nn.length < Math.ceil(n / 10); i += 7) nn.push(`Q${String(i + 1).padStart(3, '0')}`);
fs.writeFileSync(path.join(outDir, 'near_neighbours.txt'), nn.join('\n') + '\n');

const strength = { BM25: 0.9, E5: 0.5, BGE: 0.6, 'GEN-Q8': 0.35, 'GEN-BF16': 0.36, 'BIO-Q8': 0.45, 'BIO-BF16': 0.44 };
const langFactor = { HINGLISH: 0.45, 'HI-ROM': 0.5, 'HI-DEV': 0.8, EN: 1.0 };

for (const variant of VARIANTS) {
  for (const index of INDEXES) {
    const lines = [];
    for (let i = 0; i < n; i++) {
      const difficulty = rnd();
      for (const lang of LANGS) {
        const f = new Array(N);
        const boost = strength[variant] * langFactor[lang] * (index === 'A' ? 0.9 : 1) * (1.4 - difficulty);
        if (variant === 'BM25') {
          for (let j = 0; j < N; j++) {
            // many zeros, coarse values so that ties happen
            const v = rnd() < 0.55 ? 0 : Math.round(rnd() * 12) / 2 + (rnd() < 0.3 ? rnd() : 0);
            f[j] = v.toFixed(9);
          }
          const hit = rnd() < boost;
          f[targets[i]] = (hit ? 4 + Math.round(rnd() * 8) / 2 : (rnd() < 0.6 ? 0 : Math.round(rnd() * 6) / 2)).toFixed(9);
        } else {
          const coarse = rnd() < 0.25; // some queries scored on a coarse grid: ties
          for (let j = 0; j < N; j++) {
            const v = 0.2 + 0.5 * rnd();
            f[j] = (coarse ? Math.round(v * 20) / 20 : v).toFixed(6);
          }
          let tv = 0.2 + 0.5 * rnd() + (rnd() < boost ? 0.25 * rnd() + 0.1 : 0);
          if (coarse) tv = Math.round(tv * 20) / 20;
          f[targets[i]] = tv.toFixed(6);
        }
        lines.push(`Q${String(i + 1).padStart(3, '0')}\t${lang}\t${f.join('\t')}`);
      }
    }
    fs.writeFileSync(path.join(outDir, 'scores', `${variant}__${index}.tsv.gz`), zlib.gzipSync(lines.join('\n') + '\n', { level: 1 }));
    console.error(`wrote ${variant}__${index}`);
  }
}
console.error(`n = ${n}, documents = ${N}, written to ${outDir}`);
