# IR-010 Tier 1: change log, draft to version 1.0

18 December 2026. Private. Changes made after the three round 1 critiques and before any retrieval system was run on any final or reserve question. "Issue" numbers refer to `docs/05_round1_review_consolidated.md`.

No question text was changed. No retrieval result on a final or reserve question exists. The corpus, the target lists, the drafting prompt and the overlap cap are unchanged.

## Protocol

| Section | Change | Issue |
|---|---|---|
| 2 | Research question now concerns two named model files, not "biomedical specialisation". Estimand defined: equal-area-weighted mean over questions produced by this procedure | 7, 29, 37, 38, 40 |
| 3 | The four conditions are described as constructed conditions, not single-factor steps | 39 |
| 4 | Guideline label renamed "guideline-type (title rule)" | 42 |
| 5, 10 | A reserve replaces only within its own clinical area. One fixed order of work for review, checks, exclusions and reserves | 11, 26 |
| 6.1, 6.2 | Abstract-only formats given for every system. Token limits include prefixes, cut at the right. Truncation counts go in the first paragraph of results | 18, 19, 20 |
| 6.3 (new) | One run of record. Scores written to files at fixed precision. Both analyses read the same files | 10, 16, 19 |
| 6.4 (new) | What the two model files' own headers say about their relationship, and what is not known | 37 |
| 7 | Cost of the cutoff stated | 17 |
| 8 | Primary tie rule is now the expected value under random tie-breaking. Identifier rule, best case and worst case are sensitivity analyses. Four tie counts | 15 |
| 9 | Check 5 no longer consults the target; band 0.20 to 0.65. Check 7 counts numbers and covers HI-DEV. All seven checks must pass after editing. Edit log with measures before and after. Source terms reported per version. Independent review stated as not done | 21, 23, 24, 26, 34 |
| 11 | Reading the rank of a final target in a calibration search is forbidden. Band described as a coarse stopping rule | 27, 30 |
| 12 | Primary test and interval: stratified studentised bootstrap. Multiplicity: Holm, not the fixed sequence | 1, 2, 5 |
| 13 | Added S9 (near-neighbour sensitivity), S10 (method sensitivity), X6 (publication year), X7 (rare shared terms) | 1, 24, 38, 41 |
| 14 | Publication decision recorded before the run. Outside timestamp of the manifest unless the founder declines in writing | 44 |
| 15 | Automatic rule after accidental exposure. Reruns only for listed faults | 12, 36 |
| 16 | Limitations rewritten. The first four go in the first paragraph of any summary | 29, 32, 34, 38, 40 |
| 17 | Calibration figures recounted for the 24 questions passing the final checks (BM25 English MRR@10 0.28, under the band floor of 0.30). Gauge results by condition; Romanised Hindi floor risk | 27, 28 |
| Appendix A (new) | Full stop list and every check definition | 33 |
| Appendix B (new) | The reviewers' questions for human experts, gathered. None sent | |

## Statistical specification

| Section | Change | Issue |
|---|---|---|
| 1 | Estimand, area weights, variance formula. Works for any number of questions per area | 7, 11 |
| 2, 3 | Scores read from files at fixed precision. Unicode version, term order, per-index statistics, identifier form, stored values for non-retrieval. Four versions of every metric | 15, 16, 18 |
| 5 | Sign-flip test replaced by a stratified studentised bootstrap that gives the p-value and the interval together. Degenerate cases defined | 1, 2, 7 |
| 5.3 | Holm over four conditions, algorithm stated. Two formal outcomes only | 5 |
| 5.4 | Wording speaks of a difference in mean RR@10 between two files | 13, 37 |
| 5.5 (new) | Tables with every primary result: hit and miss pairs, sizes of differences, and a plain statement of what a rare unseen event could do | 1, 17, 28 |
| 6 | One method and one set of samples for all secondary analyses. Families and Holm adjustments named. McNemar dropped. Quantisation comparison reports sizes of rank change | 8, 14 |
| 7 | Shuffle test replaced by a joint sign-flip test of three contrast means. Contrasts no longer labelled as effects of language, script or mixing. Variance statement corrected | 3, 4, 39 |
| 8 | Exact rules for bands, ties, correlation and group membership | 11 |
| 9 | Closed list of seven faults. A fault voids a whole run | 12 |
| 10 | Rewritten from a new simulation with the adopted methods | 6 |
| 12, 13 | One random number generator defined in full with check values. Exact agreement required. No tolerance and no reruns | 9, 10 |

## Code, parameters and records

- `src/checks.py`: check 5 uses the English version only; check 7 counts numbers and covers HI-DEV; source terms counted per version.
- `src/check_final.py`: a `--recheck` mode that recomputes flags on the existing question files without choosing drafts again.
- `drafting/frozen_check_parameters.json`: revised band and limits, with the earlier values kept under `history`.
- `questions/*_questions.jsonl`: flags and measures recomputed. Earlier flags kept in each record as `flags_before_v1_0_checks`. Question text untouched.
- `questions/mechanical_check_report_*_v1.0_checks.json`: new reports. The earlier reports are kept.
- `analysis/validation_simulation.py` and its outputs: new.
- `assignments/round1_protocol_critique/replies/`: the three critiques as received, with a text copy of the Word file.
- The two documents were renamed from `...v1.0-draft.md` to `...v1.0.md`. Their earlier text is in git commit `26e83d8` and the commits after it.

## Effect on the questions

- Flagged final questions: 15, up from 12. New: F063 (English share of Hinglish 0.18), F093 and F146 (Hinglish less than 0.10 above Romanised Hindi).
- Flagged reserve questions: 2, unchanged.
- The first 10 questions sent for timing are unaffected.

## Deviations from the draft's own rules

- D1. The draft protocol (section 11) forbade changing any check after the final questions were drafted. Checks 5 and 7 were changed after that point. Reason: two critiques showed check 5 let the target document influence a language measure. No retrieval result existed, no question text was changed, and the change makes the checks stricter. Results had not been seen.
- D2. The draft protocol (section 5) allowed a reserve from another clinical area. Removed, before any reserve was used.
- D3. The draft's primary tie rule, primary test, interval and multiplicity rule were replaced. All four were open to revision after the critiques under the draft's own section 14 and the specification's section 11. Results had not been seen.

## Not changed, with reasons

- Overlap cap 0.50, cutoff 10, Q8_0 as the primary quantisation, the five systems, the corpus and targets.
- No independent clinical or linguistic review (issue 34): outside this tier's approved scope; founder's decision.
- No new calibration round (issue 27), no narrower Hinglish band (22), no lower cap or semantic check (25), no style measurement (43), no redraft with the title withheld (31).

## Decisions needed from the founder

1. Holm (adopted) or the fixed sequence led by Hinglish. Holm answers for all four conditions and costs Hinglish about 14 to 20 points of power in the simulated cases.
2. Whether to arrange any independent review of the questions, and when.
3. At the freeze: the publication decision, and whether to timestamp the manifest checksum outside.
4. Whether a statistician should see section 14 of the specification before the freeze.

## Revision after the founder's decisions (18 December 2026)

Made before any retrieval run on a final or reserve question. Source: `docs/07_founder_decisions.md`.

| Where | Change |
|---|---|
| Protocol 1, 9, 12, 14, 15, 16 | Founder's decisions recorded: Holm approved; independent review not required and disclosed; commitment to publish whatever the result, subject to licensing and research integrity; outside timestamp of the manifest checksum approved (checksum only); outside statistical review not a condition |
| Specification S11 (new), 10.1; protocol 12 | Bounded-difference (Hoeffding) interval with its three assumptions. The rare-event simulation rows (20% to 24% false positives) stay in the table |
| Specification 5.5 | Rule-of-three wording rewritten as a rough guide: not a confidence bound, not a maximum, not exact for stratified areas. Fractional top-ten counts defined |
| Specification 5.2, 5.3 | A non-computable primary test has p = 1 for Holm; the family stays at four |
| Specification 7 | Interaction analysis labelled secondary and approximate unless the differences are symmetric |
| Specification 12 | Second implementation written by a separate instance of the same AI system, from the specification alone, because a further outside AI cycle was ruled out. Disclosed as weaker independence |
| Specification 15, 16 (new) | File formats. 31 rulings on details raised by the two programmers and the scoring tests. One was an error in the text: the half-width printed as 0.221778 is 0.221777 |
| Protocol 6.2, 6.3, 8 | Full 768-value output read from the Gemma files; one text per call for all dense systems; ten threads; E5 truncation counts; three tie counts, not four |
| Code | `src/merge_review_edits.py` rewritten for the v1.0 rules; `src/freeze.py`; `src/retrieval/score_run.py` with guard and tests; `analysis/py/`, `analysis/js/`; `docs/08_execution_checklist.md` |
| Licences | Gemma Prohibited Use Policy and Anthropic commercial terms read; `docs/01_licences_and_terms.md` section 6 |

