# IR-010 Tier 1: statistical specification

Version 1.0. 18 December 2026. Private. Companion to "Protocol v1.0".

Status: REVISED AFTER THE ROUND 1 CRITIQUES AND THE FOUNDER'S DECISIONS OF 18 DECEMBER 2026 (`docs/07_founder_decisions.md`). NOT FROZEN. Written before any retrieval system was run on any final or reserve question. Prepared by an AI assistant. No statistician has reviewed it. Changes from the draft are listed in `docs/06_change_log_v1.0.md`.

This document is written so that two people who have never met can each write code from it and get the same numbers. Where a choice could be made two ways, one way is stated.

## 1. Data layout and estimand

- Questions: i = 1 to n, in sampling order. Planned n = 150. n is the number of frozen questions.
- Clinical areas: h = 1 to H, in ascending order of OpenAlex subfield number. H = 15. n_h is the number of frozen questions in area h. Planned n_h = 10. Exclusions can lower n_h (protocol, section 10). They cannot raise it.
- Language conditions: L in {EN, HI-DEV, HI-ROM, HINGLISH}. Whenever an order is needed it is HINGLISH, HI-ROM, HI-DEV, EN.
- Systems: BM25; E5 (multilingual-e5-base); BGE (bge-m3); GEN-Q8 and GEN-BF16 (the general Gemma file at Q8_0 and BF16); BIO-Q8 and BIO-BF16 (the biomedical Gemma file at Q8_0 and BF16).
- Indexes: TA (title plus abstract, primary) and A (abstract only, secondary).
- Each question has exactly one relevant document, its target. The corpus has N = 8,952 documents.
- The unit of analysis is the question. The four language versions of a question and the scores of all systems on it are kept together in every resampling step.

Estimand: the equal-area-weighted mean defined in protocol section 2. For any per-question quantity x(i):

    area mean      xbar_h = (1 / n_h) x sum of x(i) over the questions of area h
    estimate       M(x)   = (1 / H) x sum over h of xbar_h
    variance       V(x)   = (1 / H^2) x sum over h of s_h^2 / n_h

where s_h^2 is the sample variance of x within area h, with divisor n_h - 1. With n_h = 10 in every area, M(x) is the plain mean over the 150 questions.

If any area has fewer than 2 frozen questions, areas are not used: every analysis treats all questions as one area (H = 1), and the report says so.

## 2. Scores

For each system, index, query and document there is one score. Higher is better. All scores come from the run of record (protocol, section 6.3) and are read from its score files.

- BM25: for query q and document d, score = sum over the distinct terms t of q that occur in d of idf(t) x tf(t,d) x (k1 + 1) / (tf(t,d) + k1 x (1 - b + b x len(d) / avglen)). idf(t) = ln(1 + (N - df(t) + 0.5) / (df(t) + 0.5)). k1 = 1.5, b = 0.75. tf is the count of t in d. len(d) is the number of tokens in d. avglen is the mean of len over the corpus. A term of the query counts once, however often it occurs in the query. Terms are summed in ascending order of their Unicode code points, in 64-bit floating point. The total is written with 9 decimal places (`'%.9f'`). A document sharing no term with the query has score 0.
- df, len and avglen are computed separately for index TA and index A.
- Tokens: the text is put in Unicode NFC form, lower-cased with Python 3.9 `str.lower()` (Unicode 13.0.0), then split into maximal runs of characters whose Unicode general category starts with L, N or M. Everything else separates tokens.
- Dense systems: score = dot product of the L2-normalised query vector and the L2-normalised document vector, computed in 32-bit floating point with numpy, converted to 64-bit and written with 6 decimal places (`'%.6f'`).
- Two scores are equal if and only if the numbers parsed from their written values are equal. (A written "-0.000000" equals "0.000000".)

Only the reference implementation computes scores. The second statistical implementation starts from the score files. The scoring code is checked apart, against reference cases: a ten-document toy corpus with hand-computed BM25 scores, and for each dense system a check that a text scores 1.000000 against itself.

## 3. Rank of the target and tie handling

For one query and system, let s be the target's written score.

- g = number of documents with score > s.
- m = number of documents other than the target with score = s.
- b = number of those m documents whose identifier is smaller than the target's. Identifiers are OpenAlex work numbers (the digits after "W"), compared as integers. Every corpus identifier has this form; the corpus builder checks it.

Not retrieved: for BM25 only, if s = 0 the target is not retrieved. Every metric in section 4 is 0 under every tie rule. g, m and b are still stored, with a flag `not_retrieved`. Such queries are left out of the tie counts and counted on their own. This rule does not apply to dense systems.

Four versions of every metric f:

- Expected (primary): the mean of f(r) over r = g + 1, ..., g + m + 1.
- Identifier (sensitivity): f(g + 1 + b).
- Best case (sensitivity): f(g + 1).
- Worst case (sensitivity): f(g + m + 1).

Note for programmers: the expected version is the mean of the metric over the tied ranks. It is not the metric at the mean rank. A tie across ranks 10 and 11 has expected RR@10 of 0.05 and expected Hit@10 of 0.5.

## 4. Per-query metrics

With cutoff K = 10:

- RR@10(r) = 1 / r if r <= 10. Otherwise 0.
- Hit@k(r) = 1 if r <= k. Otherwise 0. For k = 1, 5, 10.
- RRuncut(r) = 1 / r for any r.
- Stored for every query, system and index: g, m, b, the flag, and the four versions of every metric.

Set-level metrics: MRR@10 is M(RR@10) over the questions of one language condition, in the sense of section 1. Recall@k is M(Hit@k).

## 5. Primary analysis

For each language condition L and question i:

    d(i, L) = expected RR@10 of BIO-Q8 minus expected RR@10 of GEN-Q8, on index TA.

Estimate: D(L) = M(d(., L)). Variance estimate: V(L) = V(d(., L)). Standard error: SE(L) = square root of V(L). Observed statistic: t(L) = D(L) / SE(L).

### 5.1 Why this method

The null hypothesis is that the mean difference is zero. The draft's sign-flip test is exact only if the differences are symmetric about zero, which is a stronger claim. A simulation on made-up data (section 10) showed the gap matters at n = 150 when a few large differences in one direction are balanced by many small ones in the other. The studentised bootstrap below tests the mean itself, gives the test and the interval from one calculation, and kept its error rate better than the sign-flip test, the paired t-test and the percentile and BCa intervals in that simulation.

### 5.2 Stratified studentised bootstrap

1. Bootstrap samples: B = 99,999. In each sample, for each area h in order, draw n_h questions with replacement from the n_h questions of that area, each equally likely. Section 13 fixes the random numbers. The same samples are used for all four conditions and for every secondary analysis that calls this method.
2. For each sample compute D*(L) and V*(L) exactly as in section 1, and t*(L) = (D*(L) - D(L)) / square root of V*(L). If V*(L) = 0: t* is plus infinity if D* > D, minus infinity if D* < D, and 0 if D* = D.
3. P-value, two-sided: p(L) = min(1, 2 x min(a, c)), where a = (1 + number of samples with t* >= t) / 100,000 and c = (1 + number of samples with t* <= t) / 100,000. Comparisons are made on 64-bit values with no tolerance.
4. Interval, 95%: sort the 99,999 values of t* in ascending order. Let q_lo be the 2,500th and q_hi the 97,500th (1-based). The interval is from D - q_hi x SE to D - q_lo x SE. If q_lo or q_hi is infinite the corresponding end is reported as "unbounded".
5. Degenerate cases. If V(L) = 0 and D(L) = 0, however that arises: p = 1, interval from 0 to 0. If V(L) = 0 and D(L) is not 0: the test is "not computable: no variation within areas", the raw differences are listed, and for the purposes of section 5.3 its p-value is set to 1. The interval is reported as "not computable".

The Monte Carlo standard error of p is about the square root of p x (1 - p) / 99,999: 0.0007 at p = 0.05 and 0.0004 at p = 0.0125. It is reported beside each p-value. The decision uses p as computed. Nothing is rerun with more samples.

### 5.3 Multiplicity

Holm's method over the four conditions, family-wise level 0.05.

1. Sort the four p-values in ascending order. Equal p-values are ordered HINGLISH, HI-ROM, HI-DEV, EN.
2. Adjusted p-value of the k-th smallest (k = 1 to 4): the largest, over j = 1 to k, of min(1, (5 - j) x p_(j)).
3. A condition's null hypothesis is rejected if its adjusted p-value is below 0.05.

Every condition has one of two formal outcomes: "rejected" or "not rejected". There is no "not tested" outcome.

Non-computable tests. A condition whose test is not computable (section 5.2, step 5) stays in the family of four with p = 1. It is therefore "not rejected", it is shown as "not computable, not rejected", and the other conditions are still compared against thresholds for a family of four. The family is never made smaller. If the primary analysis cannot be run at all (section 9), there is no family and no formal outcome for any condition.

The four 95% intervals are individual intervals. They are not adjusted for multiplicity and do not jointly cover the four true values with 95% probability. The report says this wherever the four are shown together. A condition can be "not rejected" by Holm while its individual interval excludes zero. When that happens both facts are stated and the formal outcome is "not rejected".

### 5.4 Wording of results

- Rejected and D(L) > 0: "the mean RR@10 was higher for the biomedical file than for the general file in condition L, by D (interval)".
- Rejected and D(L) < 0: the same with "lower".
- Not rejected: "no difference in mean RR@10 was detected in condition L at this sample size". The interval is given. The words "no difference" on their own, or "equivalent", are not used.
- No sentence says that one file "ranked targets higher" for most questions, or that "specialisation" helped or harmed. The result is a difference in a mean, between two files.

### 5.5 Tables that go with every primary result

Per language condition, from the frozen data, no tests:

Notation: h_B(i) and h_G(i) are the expected Hit@10 of BIO-Q8 and GEN-Q8 for question i. Each is the share of the target's tied ranks that fall in the top ten, so it is 0 or 1 unless a tie crosses the cutoff.

1. Top-ten table. Four expected counts, each a sum over the n questions: both = sum of h_B x h_G; biomedical only = sum of h_B x (1 - h_G); general only = sum of (1 - h_B) x h_G; neither = sum of (1 - h_B) x (1 - h_G). The four add up to n. They are whole numbers unless a tie crosses the cutoff, and are printed with two decimal places. The products treat the two files' ties as broken independently of each other; that is an assumption, and it matters only for a question where both files have a tie across the cutoff. Printed beside the table: the number of questions with a fractional h_B or h_G, and the same four counts as whole numbers under the best case and under the worst case for both files. If no question has a fractional value, the report says so and the three tables are identical. A condition where "neither" is most of the questions is at the floor, and a "not rejected" outcome there says little. Recall@k elsewhere in the report is always the mean of expected hits, and is described as such.
2. Counts of d(i, L) by size: below -0.5; -0.5 to below 0; exactly 0; above 0 to 0.5; above 0.5. These use the expected values and are whole counts of questions.
3. Found against reordered. The expected number of questions where exactly one file has the target in the top ten (biomedical only plus general only, from item 1), and the number of questions where h_B = h_G = 1 and d(i, L) is not 0.
4. Rare-event note. Let k be the number of questions whose difference is 0.5 or more in size and opposite in sign to D(L). k is reported. If k = 0 the report says: "No large difference against the direction of the result was seen in n questions. This does not show that none exists." It then gives a rough guide and labels it as one: if the questions were independent draws from a single population, a sample of n with none would be unlikely (under a 5% chance) once the true frequency of such differences passed about 3 / n, which is 2% at n = 150; at that frequency they would pull the mean by roughly 0.01 to 0.02. This guide is not a confidence bound and not a maximum. The sample here is 10 questions from each of 15 areas that may differ, so the calculation is not exact for this design. The true frequency may be higher than 3 / n, and smaller opposite differences are not covered by it at all. The simulations in section 10.1 show what can go wrong: false-positive rates of 20% to 24% when the deciding differences occur in about 1 question in 100. The note is descriptive and does not change the formal outcome. The interval that does hold without any assumption about shape is the bounded-difference interval of S11.

## 6. Secondary analyses

Rules for all of them:

- Estimates use M() of section 1. Intervals and p-values use the method of section 5.2 on the relevant per-question quantity, with the same bootstrap samples.
- P-values are labelled secondary. No secondary result is described as confirmed.
- Where an analysis repeats section 5 on other data (S4a, S5, S6, S7), Holm is applied over its four conditions. Where a family is named below, Holm is applied over that family. No adjustment is made across analyses. The number of secondary p-values is stated in the report (about 60), with the reminder that some will fall below 0.05 by chance.

The analyses:

- S1. Recall@1, @5, @10, BIO-Q8 minus GEN-Q8, per language: 12 comparisons. Per-question quantity: expected Hit@k of BIO-Q8 minus that of GEN-Q8. Method of 5.2. Holm over the 12. (The draft used McNemar's test. It is replaced so that one method and one estimand serve throughout, and so that tied targets with fractional expected hits are handled.)
- S2. Interaction across languages. Section 7.
- S3. BIO-Q8 minus each of BM25, E5 and BGE, on expected RR@10, per language: 12 contrasts, in the order BM25, E5, BGE and within each HINGLISH, HI-ROM, HI-DEV, EN. Holm over the 12.
- S4. Quantisation. (a) Section 5 repeated with BIO-BF16 minus GEN-BF16. (b) Within each file, BF16 minus Q8_0 on expected RR@10 per language, with intervals. (c) Per file and language: the number of questions whose stored g differs between BF16 and Q8_0; the number whose target is in the top ten under one and not the other; and the smallest, median and largest of the absolute change in g. The denominator is n. If one variant was not run, (b) and (c) are "not computable" for that file.
- S5. Abstract-only index: section 5 repeated on index A.
- S6. Tie sensitivity: section 5 repeated with the identifier, best-case and worst-case versions. Also: the lower bound of D(L) from the worst case for BIO-Q8 and the best case for GEN-Q8, and the upper bound from the reverse. Also the four tie counts of protocol section 8, per system, language and index.
- S7. Uncut reciprocal rank: section 5 repeated with expected RRuncut.
- S8. Absolute MRR@10 and Recall@1, @5, @10 for all seven system variants in all four languages on index TA, with intervals from 5.2 applied to the per-question metric (centred on its own estimate; no test). For each system, the differences EN minus each other language, with intervals.
- S9. Near-neighbour sensitivity. Before the freeze, with the calibration gauge model (multilingual-e5-small, `passage: ` + title + `. ` + abstract, L2-normalised): for each final target, the largest dot product with any other corpus document. The targets are sorted by that value, largest first, ties by sampling order. The first ceil(n / 10) are the near-neighbour set. This list uses documents only, not questions. S9 repeats the estimate and interval of section 5 with those questions left out (areas keep their remaining questions). No test.
- S10. Method sensitivity for the primary comparison only. (a) Sign-flip test: statistic T = sum over i of w(i) x d(i, L), with w(i) = 1 / (H x n_h); 99,999 sign vectors from section 13; p = (1 + number with |T*| >= |T| - 1e-12) / 100,000. Its null is symmetry about zero. (b) Percentile interval: the 2,500th and 97,500th of the sorted D* values from 5.2. (c) BCa interval from the same D* values: z0 = inverse normal of the share of D* strictly below D; acceleration a = sum((J - J_i)^3) / (6 x (sum((J - J_i)^2))^1.5), where J_i is the estimate with question i left out and J is the mean of the J_i; adjusted levels Phi(z0 + (z0 + z) / (1 - a x (z0 + z))) for z = -1.959964 and +1.959964; ends are the sorted D* values at positions ceil(level x 99,999), kept within 1 to 99,999. The BCa interval is "not computable" if the share below D is 0 or 1, if the jackknife denominator is 0, if 1 - a x (z0 + z) is 0 or negative, or if the lower end comes out above the upper. If any of the three disagrees with section 5.2 about whether zero is excluded, the report shows all of them side by side and gives the tables of 5.5. It does not call the result "borderline" and it does not change the formal outcome.
- S11. Bounded-difference interval for the primary comparison (conservative sensitivity analysis). For each condition: half-width E = square root of (2 x ln(40) x sum over i of w(i)^2), with w(i) = 1 / (H x n_h) and ln(40) = 3.688879454. Interval: D(L) - E to D(L) + E, cut to the range -1 to 1. With 10 questions in each of 15 areas, E = 0.221777. Also reported: p_H = min(1, 2 x exp(-D(L)^2 / (2 x sum of w(i)^2))), and whether the interval excludes zero. This is Hoeffding's inequality for a weighted sum of independent bounded terms. Assumptions, all of them: (1) every difference lies between -1 and 1, which is true by the definition of RR@10; (2) the questions are independent of one another, with the areas and the numbers per area fixed in advance; (3) the estimand is the expected value of D(L) under the sampling and drafting procedure. Nothing is assumed about symmetry, shape, spread, zeros, rare values, or the areas being alike. Under those assumptions the interval covers the estimand in at least 95% of studies at any sample size, including the rare-event cases where every other method here fails (section 10.1). The price is width: plus or minus 0.22 at n = 150, so it can exclude zero only for a difference far larger than this study expects. It is an individual interval, not adjusted for the four conditions. It is reported beside the primary interval in every summary of the primary result. It does not change the formal outcome. If the primary analysis rejects and this interval includes zero, which is the likely case for any rejection, the report says in the same sentence that the finding depends on the differences not being dominated by rare large values that the sample did not contain.

## 7. Interaction analysis

Question: is the mean difference the same in the four conditions?

Data: for each question the vector c(i) of three contrasts:

    c1(i) = d(i, HI-DEV)   - d(i, EN)
    c2(i) = d(i, HI-ROM)   - d(i, HI-DEV)
    c3(i) = d(i, HINGLISH) - d(i, HI-ROM)

The four means are equal exactly when the three contrast means are zero.

Joint test. Null hypothesis: the mean of c is the zero vector. Variances and correlations may differ freely between conditions.

1. Weights w(i) = 1 / (H x n_h). cbar = sum of w(i) x c(i). S0 = sum of w(i)^2 x c(i) c(i)' (a 3 by 3 matrix).
2. If S0 is the zero matrix, p = 1.
3. Otherwise take the eigenvalues and eigenvectors of S0. Eigenvalues below 1e-10 times the largest are treated as zero. S0+ is the pseudo-inverse built from the rest. W = cbar' S0+ cbar.
4. Reference distribution: 99,999 sign vectors (section 13). In each, every question's whole vector c(i) is multiplied by its sign, +1 or -1. Compute cbar* and W* = cbar*' S0+ cbar* with the same S0+ (S0 does not change under sign flips). p = (1 + number with W* >= W - 1e-12) / 100,000.

This replaces the draft's test, which shuffled the four differences within a question. That test assumed the four are interchangeable, which fails when conditions differ in spread or in how often both files miss. In simulation the draft test rejected in 6.5% of studies with equal means and unequal spread; this test rejected in 5.0% (section 10). Status and label. The interaction analysis is secondary. The joint test is exact only when the vector c is symmetric about zero. When it is not, the test is approximate, and it can reject too often if large differences are rare and one-sided (the weakness shown in section 10.1). Every table and sentence that reports it carries the words "secondary; approximate unless the differences are symmetric". No conclusion about a difference between conditions is described as confirmed.

Contrasts one at a time. For c1, c2, c3: estimate, interval and p-value by section 5.2, Holm over the three. A fourth, c4(i) = d(i, HINGLISH) - d(i, EN), is the sum of the three and is reported with estimate and interval only.

Reading. The contrasts compare constructed conditions (protocol, section 3). None is labelled as the effect of language, script or mixing. A contrast can be more or less precise than the primary differences, depending on how strongly the conditions move together: Var(A - B) = Var(A) + Var(B) - 2 Cov(A, B). The study is not sized for the interaction. The report will not claim that a non-significant interaction shows the difference is the same in all conditions.

## 8. Exploratory analyses

Labelled exploratory in every table. Estimates and intervals only. No p-value is used to support a claim. Group membership is fixed before the run and stays fixed in resampling. Within a subgroup, areas with fewer than 2 questions make the area-weighted method impossible, so every exploratory estimate uses the plain mean over the subgroup's questions and an unstratified version of 5.2 (H = 1) with its own samples from section 13.

- X1. Overlap bands. Sort the n questions by the EN overlap measure, ascending, ties by sampling order. Provisional cut points are after positions ceil(n / 3) and ceil(2n / 3). Each cut is then moved forward to the end of any run of equal overlap values, so questions with the same overlap are never split. If a band is left empty it is dropped and the report says so. The primary estimate is given per band and language.
- X2. By document type (trial, systematic review, guideline-type by title rule) and by clinical area: MRR@10 per system and the primary difference. Areas are shown with their n_h, for description only, without intervals.
- X3. Primary difference in HINGLISH and HI-ROM against the English share of the version (check 5 measure): scatter plot and Spearman rank correlation with average ranks for ties. "Not computable" if either variable is constant.
- X4. A reading of the 20 questions with the largest absolute d in HINGLISH. If several tie for 20th place, all of them are read. Each gets a short note, including whether a document ranked above the target answers the question equally well. The reader is an AI assistant, not a clinician, and the notes say so.
- X5. E5: mean expected RR@10 for targets cut at 512 tokens and for targets not cut, per language, with counts.
- X6. Publication year of the target, three bands: 2015 to 2020, 2021 to 2023, 2024 to 2025. The primary estimate per band and language. If the biomedical file had seen older abstracts in training, its advantage might be larger in the older bands. A flat pattern does not show the absence of exposure.
- X7. Identifying terms. Computed after the freeze, from the frozen questions and corpus. For each question version: the number of its distinct tokens that occur in the target (title plus abstract) and in 8 or fewer corpus documents in all (under 0.1% of the corpus), numbers included. Reported per condition. The primary estimate is given for questions with none and for questions with one or more, per language. This is not computed before the freeze and is never used to select or edit a question, because it is close to a keyword search score.

## 9. Faults, failures and missing values

Every frozen question is analysed in every language and system. No value is imputed.

Faults. A fault is one of the following and nothing else:

1. a vector or score that is not a finite number;
2. a vector of zero length before normalisation;
3. a query or document with no stored vector or score when the run ends;
4. a run that was interrupted or ended with an error;
5. a score file whose number of rows is not (number of queries) x 8,952 for its system and index;
6. an input whose checksum does not match the freeze manifest;
7. a failed reference case of section 2.

A fault makes the whole output of that system variant and index void. The cause is fixed, the change is recorded, the variant is run again in full for that index, and the void output is kept and listed. An unexpected, implausible or unwelcome result is not a fault and is never a reason to run anything again.

After a clean run there are no missing values: every query and document has a score.

- If a variant cannot be run cleanly after two repairs, it is reported as "not run" and contrasts involving it are not computed.
- If that variant is BIO-Q8 or GEN-Q8, the primary analysis is not run and the founder is told.
- A BM25 target with score 0 is a real outcome, not a fault (section 3).

## 10. Validation and sample size

All of this uses made-up data only. Code: `analysis/validation_simulation.py` (seed 20261229) and `analysis/sample_size_simulation.py` (seed 20261218). Outputs are beside them. The data model: a latent quality score per question and system is turned into a rank (rank 1 if the score is at or above 0, otherwise the next whole number above exp(-score)), then into RR@10; two systems share a question difficulty term. Other scenarios draw the differences directly from stated values and probabilities.

### 10.1 False-positive rate when the true mean difference is zero (n = 150, 4,000 studies per row, intended rate 5%)

| Shape of the differences | Sign-flip (draft) | Paired t | Studentised bootstrap (adopted) |
|---|---|---|---|
| Symmetric | 4.9% | 4.8% | 5.0% |
| Skewed: +0.8 in 20% of questions, -0.2 in 80% | 5.0% | 5.3% | 3.2% |
| Many zeros: 0 in 70%, +0.9 in 3%, -0.1 in 27% | 8.1% | 7.9% | 5.4% |
| Rare large: +1 in 2%, -0.05 in 40%, 0 in 58% | 18.9% | 11.3% | 6.5% |
| Rarer large: +1 in 1%, -0.025 in 40%, 0 in 59% | 23.0% | 22.7% | 23.6% |
| The critique's counterexample: +1/90 in 90 of 91, -1 in 1 of 91 | 19.7% | 19.2% | 20.1% |

Coverage of the 95% interval in the third and fourth rows: percentile 92.5% and 92.3%; BCa 94.8% and 93.0%; studentised 94.6% and 93.5%. In the last two rows every interval covers in only 76% to 80% of studies.

The bounded-difference interval of S11 on the same eight scenarios (20,000 studies each, including the two rare-event rows): it covered the true mean in every study and never excluded zero when the true mean was zero. It also never excluded zero in the two scenarios with a true difference of 0.05 to 0.06, which shows its price.

Reading. The last two rows stay in this table on purpose: with rare large differences every ordinary method tried here gave false positives in about 20% to 24% of studies. The adopted method is the best of those tried, and it is sound for moderately lopsided data. Nothing tried is sound when the differences that decide the mean occur in about 1 question in 100, because a sample of 150 often contains none of them and no method can see what is not in the sample. Section 5.5 item 4 is the plain statement of that limit.

### 10.2 Stratified against unstratified resampling (15 areas, 4,000 studies per row)

With areas that differ in difficulty, with 10 per area or with 7 to 10 per area, the stratified method rejected a true zero difference in 4.4% to 5.8% of studies and covered the true area-weighted mean in 94.2% to 95.6%. The unstratified method gave 4.9% to 6.2% and 93.8% to 95.1%.

### 10.3 Holm against the draft's fixed sequence (20,000 studies per row; share of studies with a formal rejection)

| True state | Rule | HINGLISH | HI-ROM | HI-DEV | EN | Any false rejection |
|---|---|---|---|---|---|---|
| No difference anywhere | Fixed sequence | 4.8% | 0.2% | 0.0% | 0.0% | 4.8% |
| | Holm | 1.0% | 1.2% | 1.3% | 1.2% | 4.6% |
| Same benefit in all four | Fixed sequence | 64% | 44% | 29% | 17% | |
| | Holm | 50% | 55% | 53% | 46% | |
| Benefit in HI-DEV and EN only | Fixed sequence | 4.9% | 0.3% | 0.2% | 0.2% | 4.9% |
| | Holm | 1.8% | 1.6% | 63% | 54% | 3.4% |
| Benefit in HINGLISH only | Fixed sequence | 77% | 3.8% | 0.2% | 0.0% | 3.8% |
| | Holm | 57% | 1.6% | 1.5% | 1.4% | 4.2% |

Reading. Holm answers for every condition. The fixed sequence is stronger for Hinglish and nearly blind to everything after a non-significant Hinglish result.

### 10.4 Interaction tests (2,000 studies per row)

With equal means and very unequal spread, the draft's shuffle test rejected in 6.5% and the joint test of section 7 in 5.0%. With one skewed condition: 5.7% and 5.3%. Power in two cases with unequal means was the same for both to within 1.2 points (60% and 47% to 48%).

### 10.5 What size of difference this study can detect

From the earlier simulation, at a two-sided level of 5%, the smallest true difference in MRR@10 detected in 80% of studies at n = 150 was 0.058 to 0.086, depending on how good the general file is and how alike the two files behave. Under Holm the smallest of the four p-values is compared with 0.0125. By the usual normal approximation that raises the detectable difference by a factor of about 1.19, to roughly 0.07 to 0.10. A true difference of 0.03 would usually be missed. The real spread of the differences is not known in advance. If the two files behave less alike than assumed, the detectable difference is larger.

No interim look is planned. The sample size is the number of frozen questions.

## 11. What is fixed and what may still change before the freeze

Fixed by this document: the metric definitions, the cutoff, the tie rules, the estimand and weights, the primary comparison, the test and interval method, the multiplicity rule, the numbers of samples, the random number generator and the seeds.

May change before the freeze, only through a recorded revision with its reason: any of the above. The founder approved Holm's method on 18 December 2026. No change may be made after any retrieval result on a final question has been seen.

## 12. Two implementations

The analysis is written twice, in two programming languages (Python and JavaScript), from this document only. The author of the second does not see the first code or its outputs.

Who writes them. The draft said two different AI systems. On 18 December 2026 the founder ruled out a further round of outside AI review. Both implementations are therefore written by separate instances of the same AI system (Anthropic Claude), the second one given only this specification and the input files. This is weaker than two unrelated authors: both could misread the specification in the same way. It still catches programming errors, which is its purpose. It is stated in the table of AI involvement.

Scope. The second implementation covers sections 3 to 7: ranks and ties, per-query metrics, the primary analysis, the secondary analyses S1 to S11 and the interaction analysis. The exploratory analyses of section 8 are implemented once.

Both start from the same frozen inputs in the formats of section 15. Both implement the random number generator of section 13, so both use the same bootstrap samples and sign vectors.

Required agreement:

- g, m, b and flags: exact.
- Every per-query metric, estimate, variance, t value and interval end: equal to 9 decimal places.
- Every count of bootstrap samples or sign vectors beyond the observed statistic, and so every p-value: exact, except where a t* or W* value lies within 1e-9 of the observed value. Those cases are listed, and the reference implementation's count is used.
- Eigenvalues of S0 and W: equal to 6 significant figures.

Any other disagreement is resolved by finding the error, not by choosing one result.

Before the freeze both are run on made-up score files (with ties, zero scores and uneven areas built in) and on the calibration set, and must agree as above. The agreement report is part of the freeze manifest.

## 13. Random numbers

One generator, SplitMix64, defined here in full. All arithmetic is on unsigned 64-bit integers, wrapping on overflow. `>>` is a logical right shift and `^` is exclusive or.

    state = state + 0x9E3779B97F4A7C15
    z = state
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9
    z = (z ^ (z >> 27)) * 0x94D049BB133111EB
    output = z ^ (z >> 31)

The state starts at the seed. Check values: seed 0 gives outputs 16294208416658607535, 7960286522194355700, 487617019471545679. Seed 20261220 gives 12676541181996909684, 7850112793793514625, 6678593452372236451.

Bootstrap samples (section 5.2). One stream, seed 20261220. For sample 1 to 99,999, for area h = 1 to H, for position 1 to n_h: draw an index from 0 to n_h - 1 as follows. Let limit = n_h x floor(2^64 / n_h). Take the next output u. If u >= limit, discard it and take the next. The index is u mod n_h. Index 0 is the area's first question in sampling order. The stream is never reset.

Unstratified samples for section 8: one stream per analysis, seeds 20261230 (X1), 20261231 (X2), 20261232 (X5), 20261233 (X6), 20261234 (X7), consumed in the order band or group, then as above with one area of the subgroup's size.

Sign vectors. Seed 20261227 for section 7 (one stream, used for the joint test only). Seed 20261221 plus 0, 1, 2, 3 for S10(a) in the order HINGLISH, HI-ROM, HI-DEV, EN. For vector 1 to 99,999: take ceil(n / 64) outputs. Question i (1-based, sampling order) uses bit (i - 1) mod 64 of output number floor((i - 1) / 64) + 1, where bit 0 is the least significant. Bit 1 means +1 and bit 0 means -1. Unused bits are discarded. Questions whose difference is zero still use their bit.

## 14. Open questions for a statistician

Not sent. On 18 December 2026 the founder decided that outside statistical review is not a condition for running Tier 1. The questions stay here so that a reader can see what was not checked by a statistician.

1. Is the stratified studentised bootstrap an acceptable primary method for about 150 bounded, discrete paired differences with many zeros, 10 per stratum?
2. Is there a better guard against very rare large differences than the descriptive statement of section 5.5?
3. Holm over four conditions, or a fixed sequence led by Hinglish?
4. Is the sign-flip Wald test of section 7 an acceptable joint test of three contrast means?
5. Should the equal allocation of 10 questions per area be analysed as fixed strata, as here, or otherwise?
6. Is Hoeffding's interval the right conservative companion, or is there a tighter interval that needs no more assumptions?

## 15. Input and output files

All files are UTF-8 text with Unix line ends. Fields are separated by one tab. Files ending `.gz` are gzip-compressed.

- `corpus_ids.txt`: one document identifier per line (for example `W3009858936`), 8,952 lines. The line number, from 0, is the document's column in every score file.
- `questions.tsv`: a header line, then one line per frozen question in sampling order: `qid`, `area_number` (OpenAlex subfield number), `target_id`.
- `scores/<variant>__<index>.tsv.gz`, with variant in {`BM25`, `E5`, `BGE`, `GEN-Q8`, `GEN-BF16`, `BIO-Q8`, `BIO-BF16`} and index in {`TA`, `A`}: no header. One line per query, ordered by question in sampling order and within a question HINGLISH, HI-ROM, HI-DEV, EN. Fields: `qid`, language code, then 8,952 scores in corpus order, each written as in section 2. Scores are parsed to 64-bit numbers and compared as numbers (section 2).
- `near_neighbours.txt`: the qids of the near-neighbour set of S9, one per line.
- `covariates.tsv` (reference implementation only, for section 8): a header line, then per question: `qid`, `overlap_en`, `doc_type`, `year`, `english_share_hinglish`, `english_share_hi_rom`, `e5_truncated`.
- Outputs of each implementation: `per_query.tsv` (qid, language, variant, index, g, m, b, not_retrieved, and the four versions of RR@10, Hit@1, Hit@5, Hit@10 and RRuncut, each with 12 decimal places) and `results.json` (every estimate, variance, t, p, count, interval end and table of sections 5 to 7, keyed by analysis, comparison and language). The key names are fixed by the reference implementation's `results_schema.md`, which is written from this specification before the second implementation's outputs are compared and contains no results.

## 16. Rulings on details

Both programmers, working apart, reported the same kind of gap: places where this document did not say enough for two programs to agree. Each is settled here. These rulings were made on made-up data, before the freeze, and none depends on any result.

Numbers and comparisons

1. Variance of an area. If all the values in an area are identical as 64-bit numbers, the area's mean is that value and its variance is exactly 0. Otherwise the mean is the sum in the order drawn divided by n_h, and the variance is the sum of squared deviations from that mean divided by n_h - 1. This applies to the observed data and inside every bootstrap sample. Area means are added in area order and divided by H.
2. "V* = 0", "D* > D", "D* = D", "D(L) = 0" and "share of D* strictly below D" are exact comparisons of 64-bit numbers computed as in ruling 1.
3. Near-ties. The 1e-9 rule of section 12 covers every count that compares a resampled value with an observed one: t* against t, D* against D, |T*| against |T|, W* against W. Each program writes the number of such near-ties beside the count. Where the two programs' counts differ only by near-ties, the reference count is used and the cases are listed.
4. "Equal to 9 decimal places" means an absolute difference below 5e-10. "6 significant figures" means within half a unit of the sixth figure of the reference value. An eigenvalue treated as zero is written as 0.
5. The inverse normal used in S10(c) may be any routine accurate to 1e-12. ln(40) is the constant written in S11.

Ranks and ties

6. BM25 "s = 0" is tested on the parsed number. A not-retrieved target has every metric of section 4 equal to 0, the uncut reciprocal rank included.
7. Tie counts. Three are reported, per system, language and index, with not-retrieved queries left out: (a) m > 0; (b) m > 0 and g + 1 <= 10; (c) m > 0, g + 1 <= 10 and g + m + 1 > 10. The protocol's fourth count, "ties that change the metric", is the same as (b) for RR@10 and the same as (c) for Hit@10, so it is not printed twice.

Primary and secondary analyses

8. Holm for a family of k tests: the multiplier for the j-th smallest p-value is k + 1 - j. Family order for breaking equal p-values: S1 is Hit@1, Hit@5, Hit@10 and within each the language order; section 7 is c1, c2, c3.
9. A variant that was not run: contrasts that need it are not computed, and a secondary family is made of the contrasts that exist. (The rule that a family is never made smaller concerns the four primary tests and non-computable tests.)
10. "Section 5 repeated" (S4a, S5, S6, S7) means sections 5.2 and 5.3. The tables of 5.5 are produced for the primary comparison only.
11. Analyses that give an interval and no test (S4b, S8, S9, c4): if V = 0, the interval runs from the estimate to the estimate and is marked "no variation".
12. S4(b) and S4(c) use index TA. In S4(c), "in the top ten" means g + 1 <= 10. The median of an even number of values is the mean of the two middle ones.
13. S8, "EN minus each other language": given for MRR@10 and Recall@1, @5, @10.
14. S9. `near_neighbours.txt` is taken as given and its size is checked against ceil(n / 10) and reported. The bootstrap stream is started again from seed 20261220 with the reduced area sizes. If a reduced area has fewer than 2 questions, the one-area rule of section 1 applies to the questions that remain.
15. S10. "Excludes zero" means: for an interval, both ends are finite and strictly on the same side of zero; for the sign-flip test, p < 0.05. A non-computable interval takes no part in the comparison. If the primary test is not computable, the percentile and BCa intervals are "not computable" too, the sign-flip test is still run, and the disagreement flag is empty. In the jackknife, J_i is the area-weighted estimate with question i removed from its area.
16. Section 5.5. Item 2 bins: below -0.5; from -0.5 up to but not including 0; exactly 0; above 0 up to and including 0.5; above 0.5. Item 4: if D(L) is exactly 0, k is not defined and is left empty; the numbers of differences at or above 0.5 and at or below -0.5 are always printed.
17. Section 7. Eigenvalues at or above 1e-10 times the largest are kept. "S0 is the zero matrix" means all nine entries are exactly 0.
18. One-area rule (section 1). When it applies, w(i) = 1 / n everywhere and the bootstrap draws from one area of n questions in sampling order.
19. Missing or malformed inputs. A missing score file means that variant and index were "not run". A score file with the wrong number of rows or fields, a wrong question or language order, or a score that is not a finite number stops the program: these are faults under section 9.

Added after the second round of programmer reports

21. D* against D. Wherever a resampled estimate D* is compared with the observed D (the V* = 0 case of section 5.2 step 2, and the BCa share "strictly below D" in S10), the two are treated as equal when they differ by 1e-9 or less. So "D* > D" means D* > D + 1e-9, "D* < D" means D* < D - 1e-9. This replaces the exact comparison of ruling 2 for these cases only, because the BCa interval ends depend on the count and would otherwise differ between correct programs.
22. If the primary test has V = 0 and D = 0, the percentile and BCa intervals are "not computable" and the S10 disagreement flag is empty.
23. A near-tie (ruling 3) is a resampled value within 1e-9 of the observed value itself.
24. S9 with fewer than 2 questions remaining: "not computable". S1 when BIO-Q8 or GEN-Q8 was not run: not computed, no family. The number of not-retrieved queries is printed per system, index and language beside the tie counts.

Scoring (from the scoring code's reference tests, on toy texts and documents only)

25. Text normalisation. Queries are put in NFC form for every system. Document text is put in NFC form for BM25 and passed as stored in the corpus to the dense systems (one corpus document is not in NFC form).
26. One text per call is used for every dense system, not only the Gemma files. Vectors are normalised in 32-bit numpy after the length is checked. The thread count is fixed at 10 and recorded in the run log.
27. Truncation at a token limit keeps the first tokens up to the limit, as each library does it: the Gemma path drops the end token of an over-long text, the E5 and BGE tokenisers keep theirs. No Gemma or BGE document is over its limit. For E5 (limit 512), 3,379 of 8,952 documents are over the limit on the title plus abstract index and 2,516 on the abstract-only index. This is a large share and is reported wherever E5 appears.
28. The Gemma files produce 768 output values. The library's ordinary embedding call returns only the first 512 for these files, so the scoring code reads all 768 itself, and a reference test checks the length.
29. A written score of "-0.000000" can occur and equals zero (section 2). Its count is in every run log.

From the first comparison of the two programs on made-up inputs

30. t* against t. In section 5.2 step 3, a resampled t* within 1e-9 of the observed t counts as equal to it: "t* >= t" means t* >= t - 1e-9 and "t* <= t" means t* <= t + 1e-9. With discrete data many resampled values equal the observed one, and the last binary digit must not decide which side they fall on. On the first comparison the two programs differed in such counts by 10 to 126 samples out of 99,999 for this reason alone. The interval of step 4 is unchanged.
31. When the observed V is 0, no bootstrap is run for that analysis and the count of zero-variance samples is written as 0.

Exploratory analyses (reference implementation only)

20. X1: the first cut is moved forward before the second, and the second is never placed before the first. X2: the bootstrap is run over the document-type groups in the order trial, systematic review, guideline-type; areas have no intervals. A subgroup of one question still uses its random numbers and is "not computable". X6: a year outside 2015 to 2025 is left out and counted.

