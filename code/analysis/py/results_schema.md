# IR-010 Tier 1: output schema of the statistical implementations

Fixed by the reference implementation (`analysis/py/analyse.py`), written from the statistical specification v1.0 (`docs/04_statistical_specification_v1.0.md`). This file gives key names, types, fixed text values and file layouts only. It contains no result of any run.

Every choice of method or convention is in the specification, section 16 ("Rulings on details"). Nothing in this file adds a rule; where this file and the specification seem to differ, the specification governs.

Both implementations are called as `<program> <input_dir> <output_dir>` and write two files into `<output_dir>`: `per_query.tsv` and `results.json`. Both are UTF-8 with Unix line ends.

## 1. Fixed orders and names

- Languages, always in this order: `HINGLISH`, `HI-ROM`, `HI-DEV`, `EN`.
- Variants, in this order: `BM25`, `E5`, `BGE`, `GEN-Q8`, `GEN-BF16`, `BIO-Q8`, `BIO-BF16`.
- Indexes, in this order: `TA`, `A`.
- Metric names: `rr10`, `hit1`, `hit5`, `hit10`, `rruncut`.
- Tie versions: `expected`, `identifier`, `best`, `worst`.
- Questions are always in sampling order (the row order of `questions.tsv`).
- B: the number of bootstrap samples and of sign vectors fixed by the specification.

## 2. `per_query.tsv`

Tab-separated. One header line, then one line per (index, variant, question, language).

Header line, exactly (28 names, one tab between each):

    qid language variant index g m b not_retrieved rr10_expected rr10_identifier rr10_best rr10_worst hit1_expected hit1_identifier hit1_best hit1_worst hit5_expected hit5_identifier hit5_best hit5_worst hit10_expected hit10_identifier hit10_best hit10_worst rruncut_expected rruncut_identifier rruncut_best rruncut_worst

Row order: index (`TA`, then `A`); within it variant (order of section 1); within it question (sampling order); within it language (order of section 1). A variant and index that was not run has no rows. The comparison program matches rows by (qid, language, variant, index), so a different row order is not a disagreement.

| Column | Format |
|---|---|
| `qid`, `language`, `variant`, `index` | text |
| `g`, `m`, `b` | whole numbers, no decimals |
| `not_retrieved` | `1` or `0` |
| the twenty metric columns | fixed notation, 12 decimal places |

g, m and b are written for not-retrieved queries too.

## 3. `results.json`: conventions

- One JSON object. Key order inside objects does not matter.
- Numbers are JSON numbers at full 64-bit precision. A count may be written with or without a decimal point.
- JSON cannot hold infinity or "not a number"; neither is ever written. The fixed text values below are used instead. They are case-sensitive and must match exactly.
- `null` means "does not apply here".
- "language -> X" means an object with the four language codes as keys (unless a smaller set is stated), each holding X.

Fixed text values:

| Where | Text value | Meaning |
|---|---|---|
| `q_lo`, `q_hi` | `"inf"`, `"-inf"` | the sorted t* value at that position is plus or minus infinity |
| `ci_lower`, `ci_upper` | `"unbounded"` | that end of the interval is unbounded (its t* value is infinite) |
| `ci_lower`, `ci_upper`; `lower`, `upper` in S10 | `"not computable"` | the interval is not computable |
| `status` of a TEST object | `"ok"` | |
| | `"degenerate: V = 0 and D = 0"` | section 5.2 step 5, first case |
| | `"not computable: no variation within areas"` | section 5.2 step 5, second case |
| `status` of an INTERVAL object | `"ok"` | |
| | `"no variation"` | V = 0 (ruling 11) |
| `status` of an analysis or sub-analysis | `"ok"` | |
| | `"not run"` | a variant it needs was not run, or the primary analysis was not run |
| | `"not computable"` | S4(b), S4(c): one of the two variants of that file was not run. S9: fewer than 2 questions remain |
| `outcome` | `"rejected"`, `"not rejected"`, `"not computable, not rejected"` | formal outcome within its Holm family |
| `status` of the joint test | `"ok"`, `"S0 is the zero matrix"` | |
| `status` of S10 `percentile` | `"ok"`, `"not computable: the primary test has V = 0"` | |
| `status` of S10 `bca` | `"ok"` | |
| | `"not computable: the primary test has V = 0"` | |
| | `"not computable: share of D* below D is 0 or 1"` | |
| | `"not computable: jackknife denominator is 0"` | |
| | `"not computable: 1 - a x (z0 + z) is 0 or negative"` | |
| | `"not computable: lower end above upper end"` | |

The BCa conditions are tested in the order listed; the first that holds gives the status.

Keys named `note` and `missing` hold free text. They must be present where shown but their wording is not compared.

Top-level keys:

| Key | Compared between implementations |
|---|---|
| `meta` | no |
| `inputs` | no |
| `design` | yes |
| `primary` | yes |
| `secondary` | yes |
| `exploratory` | no (reference implementation only; a second implementation may leave it out) |

## 4. Shared objects

### 4.1 TEST object (estimate, test and interval; specification section 5.2)

| Key | Type | Content |
|---|---|---|
| `status` | text | one of the three TEST values of section 3 |
| `n` | whole number | number of questions in the analysis |
| `estimate` | number | D |
| `variance` | number | V |
| `se` | number | square root of V |
| `t` | number, or null when V = 0 | D / SE |
| `n_ge` | whole number, or null when V = 0 | number of samples with t* >= t - 1e-9 (ruling 30) |
| `n_le` | whole number, or null when V = 0 | number of samples with t* <= t + 1e-9 (ruling 30) |
| `n_near_ties` | whole number, or null when V = 0 | near-tie count for `n_ge` and `n_le`: number of samples with \|t* - t\| <= 1e-9 |
| `p` | number; exactly 1 when status is degenerate; null when status is not computable | two-sided p-value |
| `p_mc_se` | number; 0 when status is degenerate; null when status is not computable | square root of p x (1 - p) / B |
| `p_for_holm` | number | `p`, or 1 when status is not computable |
| `q_lo` | number, `"inf"`, `"-inf"`, or null when V = 0 | the lower of the two sorted t* values of step 4 |
| `q_hi` | number, `"inf"`, `"-inf"`, or null when V = 0 | the upper one |
| `ci_lower` | number, `"unbounded"` or `"not computable"` | D - q_hi x SE; 0 when status is degenerate |
| `ci_upper` | number, `"unbounded"` or `"not computable"` | D - q_lo x SE; 0 when status is degenerate |
| `n_zero_variance_samples` | whole number | number of samples with V* = 0; written as 0 when the observed V is 0 (ruling 31) |
| `raw_values` | list of numbers when status is not computable, otherwise null | the per-question values, sampling order |

### 4.2 HOLM keys (added to every TEST object that belongs to a Holm family)

| Key | Type | Content |
|---|---|---|
| `holm_rank` | whole number from 1 | position after sorting `p_for_holm` ascending, equal values in the family's order |
| `holm_adjusted_p` | number | adjusted p-value |
| `holm_rejected` | true/false | adjusted p-value below 0.05 |
| `outcome` | text | `"not computable, not rejected"` when status is not computable; otherwise `"rejected"` or `"not rejected"` |

"TEST+HOLM" below means a TEST object with these four keys added.

### 4.3 INTERVAL object (estimate and interval, no test)

| Key | Type | Content |
|---|---|---|
| `status` | text | `"ok"` or `"no variation"` |
| `n` | whole number | |
| `estimate`, `variance`, `se` | numbers | of the quantity itself |
| `q_lo`, `q_hi` | number, `"inf"`, `"-inf"`, or null when V = 0 | as in 4.1, with t* centred on the quantity's own estimate |
| `ci_lower`, `ci_upper` | number or `"unbounded"`; both equal to `estimate` when status is `"no variation"` | |
| `n_zero_variance_samples` | whole number | as in 4.1; 0 when status is `"no variation"` |

### 4.4 NOT-RUN object

`{"status": "not run", "missing": <free text>}`. The `missing` key may be absent where the tables below show `{"status": "not run"}` alone.

## 5. `meta`, `inputs`, `design`

`meta` (not compared): `specification` (text), `implementation` (text), `B` (whole number), `language_order`, `variants`, `indexes` (lists of text).

`inputs` (not compared): `n_questions`, `n_documents` (whole numbers); `not_run` (list of text `<variant>__<index>`); `negative_zero_scores` (whole number); `near_neighbour_set_size` (whole number or null); `covariates_present` (true/false); `notes` (list of text).

`design` (compared):

| Key path | Type | Content |
|---|---|---|
| `design.n` | whole number | number of questions |
| `design.areas_used` | true/false | false when the one-area rule applies |
| `design.H` | whole number | number of areas used (1 under the one-area rule) |
| `design.area_numbers` | list of whole numbers ascending; null under the one-area rule | |
| `design.n_h` | list of whole numbers in the order of `area_numbers`; a one-item list holding n under the one-area rule | |
| `design.note` | free text or null | |

## 6. `primary`

If BIO-Q8 or GEN-Q8 on index TA was not run, `primary` is a NOT-RUN object. Otherwise:

| Key path | Type | Content |
|---|---|---|
| `primary.status` | text | `"ok"` |
| `primary.comparison` | text | `"BIO-Q8 minus GEN-Q8"` |
| `primary.metric` | text | `"rr10"` |
| `primary.version` | text | `"expected"` |
| `primary.index` | text | `"TA"` |
| `primary.by_language.<LANG>` | TEST+HOLM | one family of four in language order |
| `primary.tables.<LANG>` | TABLES object | specification section 5.5 |

TABLES object:

| Key path (under `primary.tables.<LANG>`) | Type | Content |
|---|---|---|
| `n` | whole number | |
| `top_ten.expected.both`, `.bio_only`, `.gen_only`, `.neither` | numbers | expected counts, full precision |
| `top_ten.n_fractional` | whole number | questions with a fractional expected Hit@10 for either file |
| `top_ten.best.both`, `.bio_only`, `.gen_only`, `.neither` | whole numbers | best case for both files |
| `top_ten.worst.both`, `.bio_only`, `.gen_only`, `.neither` | whole numbers | worst case for both files |
| `size_counts.below_minus_0.5` | whole number | item 2, first bin |
| `size_counts.minus_0.5_to_below_0` | whole number | second bin |
| `size_counts.exactly_0` | whole number | third bin |
| `size_counts.above_0_to_0.5` | whole number | fourth bin |
| `size_counts.above_0.5` | whole number | fifth bin |
| `found_vs_reordered.expected_exactly_one_in_top_ten` | number | `bio_only` + `gen_only` of `top_ten.expected` |
| `found_vs_reordered.n_both_in_top_ten_and_d_nonzero` | whole number | item 3, second count |
| `rare_event.k` | whole number, or null when D is exactly 0 | item 4 |
| `rare_event.n_at_or_above_0.5` | whole number | differences at or above 0.5 |
| `rare_event.n_at_or_below_minus_0.5` | whole number | differences at or below -0.5 |
| `rare_event.rough_guide_frequency` | number | 3 / n |

(The key names `size_counts.below_minus_0.5` and so on contain a full stop; the paths above are written with full stops as separators only for display.)

## 7. `secondary`

Keys `S1` to `S11`, all always present. When the primary analysis was not run, `S2`, `S9`, `S10` and `S11` are NOT-RUN objects. An analysis whose required variants are missing is a NOT-RUN object, except where a finer rule is stated.

### S1

| Key path | Type |
|---|---|
| `secondary.S1.status` | `"ok"` |
| `secondary.S1.by_metric.<hit1|hit5|hit10>.<LANG>` | TEST+HOLM; one family of twelve, order `hit1`, `hit5`, `hit10` and within each the language order |

### S2 (specification section 7)

| Key path | Type | Content |
|---|---|---|
| `secondary.S2.status` | `"ok"` | |
| `secondary.S2.joint.status` | text | `"ok"` or `"S0 is the zero matrix"` |
| `secondary.S2.joint.cbar` | list of 3 numbers | order c1, c2, c3 |
| `secondary.S2.joint.S0` | list of 3 lists of 3 numbers | rows and columns in the order c1, c2, c3 |
| `secondary.S2.joint.eigenvalues` | list of 3 numbers | largest first; one treated as zero is written as 0; `[0, 0, 0]` for the zero matrix |
| `secondary.S2.joint.rank` | whole number | number of eigenvalues kept (0 for the zero matrix) |
| `secondary.S2.joint.W` | number; null for the zero matrix | |
| `secondary.S2.joint.n_ge` | whole number; null for the zero matrix | sign vectors with W* >= W - 1e-12 |
| `secondary.S2.joint.n_near_ties` | whole number; null for the zero matrix | near-tie count for `n_ge`: sign vectors with \|W* - W\| <= 1e-9 |
| `secondary.S2.joint.p` | number | 1 for the zero matrix |
| `secondary.S2.contrasts.<c1|c2|c3>` | TEST+HOLM | one family of three, order c1, c2, c3 |
| `secondary.S2.contrasts.c4` | INTERVAL | |

### S3

| Key path | Type |
|---|---|
| `secondary.S3.status` | `"ok"` |
| `secondary.S3.by_system.<BM25|E5|BGE>.<LANG>` | TEST+HOLM; one family in the order BM25, E5, BGE and within each the language order, made of the systems that were run |
| `secondary.S3.by_system.<system>` for a system not run | `{"status": "not run"}` |

### S4

| Key path | Type | Content |
|---|---|---|
| `secondary.S4.a` | NOT-RUN object, or: | |
| `secondary.S4.a.status` | `"ok"` | |
| `secondary.S4.a.by_language.<LANG>` | TEST+HOLM | family of four |
| `secondary.S4.b.<GEN|BIO>.status` | `"ok"` or `"not computable"` (then with `missing`) | |
| `secondary.S4.b.<GEN|BIO>.by_language.<LANG>` | INTERVAL | BF16 minus Q8_0 |
| `secondary.S4.c.<GEN|BIO>.status` | `"ok"` or `"not computable"` (then with `missing`) | |
| `secondary.S4.c.<GEN|BIO>.by_language.<LANG>.n` | whole number | the denominator |
| `...n_g_differs` | whole number | |
| `...n_top_ten_differs` | whole number | |
| `...abs_change_g_min` | whole number | |
| `...abs_change_g_median` | number | |
| `...abs_change_g_max` | whole number | |

### S5, S7

| Key path | Type |
|---|---|
| `secondary.S5.status`, `secondary.S7.status` | `"ok"` |
| `secondary.S5.by_language.<LANG>` | TEST+HOLM, family of four (index A) |
| `secondary.S7.by_language.<LANG>` | TEST+HOLM, family of four (uncut reciprocal rank) |

### S6

| Key path | Type | Content |
|---|---|---|
| `secondary.S6.status` | `"ok"` (or the NOT-RUN keys) | |
| `secondary.S6.by_version.<identifier|best|worst>.<LANG>` | TEST+HOLM | a family of four per version |
| `secondary.S6.bounds.<LANG>.lower` | number | |
| `secondary.S6.bounds.<LANG>.upper` | number | |
| `secondary.S6.tie_counts.<INDEX>.<VARIANT>.<LANG>.n_not_retrieved` | whole number | not-retrieved queries, counted apart (ruling 24); 0 for every variant other than BM25 |
| `...n_any_tie` | whole number | ruling 7 (a) |
| `...n_tie_touches_top_ten` | whole number | ruling 7 (b) |
| `...n_tie_crosses_cutoff` | whole number | ruling 7 (c) |
| `secondary.S6.tie_counts.<INDEX>.<VARIANT>` for a variant and index not run | `{"status": "not run"}` | |

`tie_counts` is always present, also when the rest of S6 is not run.

### S8 (index TA)

Metric labels: `mrr10`, `recall1`, `recall5`, `recall10`.

| Key path | Type |
|---|---|
| `secondary.S8.absolute.<VARIANT>.<label>.<LANG>` | INTERVAL |
| `secondary.S8.en_minus.<VARIANT>.<label>.<HINGLISH|HI-ROM|HI-DEV>` | INTERVAL of (EN value minus that language's value) |
| `secondary.S8.absolute.<VARIANT>`, `secondary.S8.en_minus.<VARIANT>` for a variant not run | `{"status": "not run"}` |

S8 has no `status` key of its own.

### S9

| Key path | Type | Content |
|---|---|---|
| `secondary.S9.status` | `"ok"`, or `"not computable"` when fewer than 2 questions remain (then `design` and `by_language` are absent) | (NOT-RUN object if `near_neighbours.txt` is absent) |
| `secondary.S9.set_size` | whole number | lines in `near_neighbours.txt` |
| `secondary.S9.expected_set_size` | whole number | ceil(n / 10) |
| `secondary.S9.set_size_ok` | true/false | |
| `secondary.S9.n_excluded` | whole number | |
| `secondary.S9.excluded_qids` | list of text | sampling order |
| `secondary.S9.design.n`, `.areas_used`, `.H`, `.area_numbers`, `.n_h` | as in `design` | for the remaining questions |
| `secondary.S9.by_language.<LANG>` | INTERVAL | |

### S10

| Key path (under `secondary.S10.by_language.<LANG>`) | Type | Content |
|---|---|---|
| `sign_flip.T` | number | |
| `sign_flip.n_ge` | whole number | sign vectors with \|T*\| >= \|T\| - 1e-12 |
| `sign_flip.n_near_ties` | whole number | near-tie count for `n_ge`: sign vectors with \|\|T*\| - \|T\|\| <= 1e-9 |
| `sign_flip.p` | number | |
| `sign_flip.excludes_zero` | true/false | p < 0.05 |
| `percentile.status` | text | section 3 |
| `percentile.lower`, `percentile.upper` | numbers, or `"not computable"` | |
| `percentile.excludes_zero` | true/false; null when not computable | |
| `bca.status` | text | section 3 |
| `bca.n_below` | whole number; null when the primary test has V = 0 | samples with D* strictly below D (ruling 21) |
| `bca.n_near_ties` | whole number; null when the primary test has V = 0 | near-tie count for `n_below`: samples with \|D* - D\| <= 1e-9 |
| `bca.z0`, `bca.a` | numbers, or null if not reached | |
| `bca.level_lower`, `bca.level_upper` | numbers, or null if not reached | the two adjusted levels |
| `bca.pos_lower`, `bca.pos_upper` | whole numbers (1-based), or null if not reached | |
| `bca.lower`, `bca.upper` | numbers, or `"not computable"` | |
| `bca.excludes_zero` | true/false; null when not computable | |
| `primary_excludes_zero` | true/false; null when the primary interval is `"not computable"` | from the section 5.2 interval, ruling 15 (false for the 0 to 0 interval) |
| `any_disagreement` | true/false; null when the primary test has V = 0 (rulings 15 and 22) | true if any non-null `excludes_zero` of the three differs from `primary_excludes_zero` |

Also `secondary.S10.status` = `"ok"`.

"Not reached" for BCa: the conditions are tested in the order of section 3; values computed before the failing condition are written (for example `z0` when the jackknife denominator is 0; `z0`, `a`, both levels and both positions when the lower end is above the upper), later ones are null. When the adjusted-level denominator fails for either z, both levels and both positions are null.

### S11

| Key path | Type | Content |
|---|---|---|
| `secondary.S11.status` | `"ok"` | |
| `secondary.S11.sum_w2` | number | sum of w(i)^2 |
| `secondary.S11.half_width` | number | E |
| `secondary.S11.by_language.<LANG>.lower`, `.upper` | numbers | after cutting to -1 and 1 |
| `secondary.S11.by_language.<LANG>.p_h` | number | |
| `secondary.S11.by_language.<LANG>.excludes_zero` | true/false | tested on the interval after cutting to -1 and 1: `lower` > 0 or `upper` < 0 |

## 8. `exploratory` (reference implementation only; not compared)

`label` (text); `X1` to `X7`, each with `status`: `"ok"`, or text starting `"skipped: "`.

- `X1`: `bands`: list of objects with `band` (`low`, `middle`, `high`), `n`, `overlap_min`, `overlap_max`, `primary_difference` (language -> INTERVAL); `note`.
- `X2`: `by_doc_type`: type -> object with `n`, `mrr10` (variant -> language -> INTERVAL), `primary_difference` (language -> INTERVAL); `by_area`: area number -> object with `n_h`, `mrr10` (variant -> language -> number), `primary_difference` (language -> number).
- `X3`: `HINGLISH` and `HI-ROM`, each an object with `n`, `spearman` (number or `"not computable"`), `points` (list of [qid, share, difference], or null).
- `X4`: `questions`: list of objects with `qid`, `d_hinglish`, largest absolute value first; `note`.
- `X5`: `cut` and `not_cut`, each with `n`, `mean_rr10` (language -> INTERVAL, or null for an empty group).
- `X6`: `bands`: list of objects with `band`, `n`, `primary_difference` (language -> INTERVAL, or null for an empty band); `n_outside_2015_2025`.
- `X7`: `status` only.

A subgroup of fewer than 2 questions gives, in place of an INTERVAL, an object with `status` = `"not computable: fewer than 2 questions"`, `n`, `estimate`.

## 9. Near-tie count keys, in one place

Every count that compares a resampled value with an observed one has a near-tie count named `n_near_ties` in the same object (rulings 3 and 23):

| Object | Count key(s) | `n_near_ties` counts |
|---|---|---|
| TEST | `n_ge`, `n_le` | samples with \|t* - t\| <= 1e-9 |
| `secondary.S2.joint` | `n_ge` | sign vectors with \|W* - W\| <= 1e-9 |
| S10 `sign_flip` | `n_ge` | sign vectors with \|\|T*\| - \|T\|\| <= 1e-9 |
| S10 `bca` | `n_below` | samples with \|D* - D\| <= 1e-9 |

## 10. How the two outputs are compared

`analysis/py/compare_outputs.py <reference_dir> <other_dir>` applies specification section 12 and ruling 4 to `per_query.tsv` and to `design`, `primary` and `secondary` of `results.json`: text, true/false, null and structure exact; numbers to 9 decimal places; `eigenvalues` and `W` to 6 significant figures; `n_ge`, `n_le` and `n_below` exact unless the difference is no larger than the reference's `n_near_ties` in the same object, in which case it is listed and the reference count stands (ruling 3).
