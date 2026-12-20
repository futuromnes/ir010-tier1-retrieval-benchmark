# IR-010 Tier 1: known-item retrieval of English medical abstracts from English, Hindi, Romanised Hindi and Hinglish questions

Protocol, version 1.0. 18 December 2026. Private until the founder approves publication.

Status: REVISED AFTER THE ROUND 1 CRITIQUES AND THE FOUNDER'S DECISIONS OF 18 DECEMBER 2026 (`docs/07_founder_decisions.md`). NOT FROZEN. It becomes the frozen protocol only when the steps in section 14 are complete and the founder approves in writing.

History. The draft (git commit `26e83d8`) was written before any question was drafted. Section 17 and check 7 were added after calibration and before any final question was drafted. This version was written after three independent AI critiques (ChatGPT, Grok, Muse) and before any retrieval system was run on any final or reserve question. Every change and its reason is in `docs/06_change_log_v1.0.md`. Every critique finding and the decision on it is in `docs/05_round1_review_consolidated.md`.

The statistical details are in the companion "Statistical specification v1.0". Where the two differ, the statistical specification wins.

Prepared by an AI assistant (Anthropic Claude) for Impossible Research. No statistician, clinician or Hindi linguist has reviewed this protocol. The three critiques came from AI systems. Agreement among AI systems is not evidence.

## 1. What this study is

A source-grounded known-item retrieval benchmark. Each question is written from one target document. The target is fixed before the question exists and before any retrieval system is run. A system scores by where it ranks that one document. No relevance judging is done.

It is an exploratory technical study with 150 questions. Its aim is a transparent, reproducible, openly accessible piece of research that others can test, challenge and build on. It makes no claim of clinical validation. It is separate from the larger human-judged study planned earlier, which is unchanged.

A small private pilot was run earlier on other data. Its queries, documents and results are not used here and are not described in this protocol.

## 2. Research question, estimand and hypotheses

Question: do two named embedding model files differ in how highly they rank a known English medical abstract, when the question is written in English, Hindi in Devanagari, Romanised Hindi, or Hinglish?

The two files are the community GGUF conversions of Google's EmbeddingGemma for Biomedicine and of EmbeddingGemma 2, at the same quantisation (section 6).

What this comparison can and cannot say. The biomedical file's own metadata names EmbeddingGemma 2 as its base model, and the two files have the same architecture and the same number of tensors (section 6.4). That is a declared relationship. It is not proof that biomedical training is the only difference between the files. The training data of the biomedical model is described only in part, and some target abstracts may have been in it. So a difference found here is a difference between these two files on this benchmark. It is not a measured effect of "biomedical specialisation" in general, and it cannot be separated from possible exposure to the target abstracts in training.

Estimand. For each language condition L: the mean difference in reciprocal rank at cutoff 10 (biomedical file minus general file) over questions produced by this protocol's frozen drafting, checking and review procedure from targets drawn at random from the frozen corpus, with each of the 15 clinical areas given equal weight. Inference is conditional on the frozen corpus. The 10 targets per area are drawn from 585 to 609 documents per area, under 2% of each, so no finite-population correction is made.

This population is narrow by design. It is not the population of questions that clinicians or Hindi speakers ask. The questions are machine-drafted from the target, written in English first, adapted to the other three conditions, and tuned to a chosen level of lexical difficulty (section 11).

For each language condition L:

- Null hypothesis H0(L): the mean difference defined above is zero.
- Alternative H1(L): it is not zero.

All tests are two-sided. The study has no directional prediction. A lower score for the biomedical file is as reportable as a higher one.

Secondary question: is the mean difference the same in the four language conditions?

## 3. Language conditions

The four conditions follow the IR-010 language design.

| Code | Condition | Definition |
|---|---|---|
| EN | English | Plain English as an informed reader would type it |
| HI-DEV | Hindi, Devanagari | Everyday Hindi in Devanagari script |
| HI-ROM | Romanised Hindi | The same Hindi words as HI-DEV, in Roman letters, with no deliberate English mixing |
| HINGLISH | Hinglish | Hindi and English mixed, in Roman letters |

Borrowed-word rules, from the IR-010 design:

1. An English-origin word is allowed in both Hindi conditions if a Hindi speaker with little English would use it in everyday speech (doctor, hospital, operation, tablet, BP, sugar, report), and for medicine names.
2. Where an everyday Hindi word exists and is the commoner choice, the Hindi conditions use it.
3. English phrases, connectives, and English verbs or adjectives carrying Hindi grammar belong to Hinglish only.
4. HI-DEV and HI-ROM use the same words. Only the script differs.
5. Medical terms with no everyday Hindi equivalent (drug names, trial terms, named scores, abbreviations) are kept as borrowed words in every condition. In HI-DEV they may be written in Devanagari or left in Roman letters as abbreviations.

One difference from the IR-010 design. There, the share of English in Hinglish is not prescribed. Here the mixing level is controlled, because the questions are machine-drafted (section 9, check 5). The measured shares are reported for every question.

The four are constructed query conditions. They are not single-factor steps. EN to HI-DEV changes the language and the script together. HI-ROM to HINGLISH changes vocabulary, and may change specificity and sentence shape with it. A difference between two conditions is reported as a difference between two constructed conditions. It is not attributed to "language", "script" or "mixing" alone.

## 4. Corpus

- 8,952 English abstracts of randomised trials, systematic reviews and guideline-type documents in human medicine, published 2015 to 2025.
- Source: OpenAlex API (metadata released under CC0). Each work has licence CC BY on its publisher copy according to the OpenAlex licence field.
- 15 clinical areas (OpenAlex subfields of Medicine): cardiology; oncology; endocrinology and diabetes; infectious diseases; pulmonary and respiratory medicine; psychiatry and mental health; clinical neurology; ophthalmology; obstetrics and gynaecology; paediatrics; gastroenterology; nephrology; rheumatology; dermatology; surgery.
- Selection: a seeded random sample in each area and document type, by a documented query. No hand-picking.
- Removed by rule before freezing: records with no abstract; abstracts under 80 or over 700 words; non-English records; retracted works and notices; records with no DOI; titles naming animal or in vitro work; works with the same normalised title; works whose abstract word set has Jaccard similarity of 0.60 or more with an earlier work.
- Document types are assigned by the query that drew the work. "Randomised trial" and "systematic review" come from OpenAlex's automated study-design tags. "Guideline-type (title rule)" means the title contains "guideline", "guidelines", "consensus statement" or "position statement". Some of these are papers about guidelines. No type label was checked by a person.
- The corpus was frozen with a SHA-256 checksum before targets were sampled. It does not change.

Details and counts are in `docs/02_corpus.md`.

## 5. Targets

Drawn with fixed seeds from the frozen corpus, before any question was written.

- 13 documents per clinical area, without replacement: 10 final, 1 reserve, 2 calibration.
- Totals: 150 final targets, 15 reserve targets, 30 calibration targets. The three sets are disjoint.
- The final list has one seeded random order, called the sampling order. The reserve list also has a seeded order.
- A reserve target is used only to replace a final target excluded under section 10, and only in the same clinical area. If an area's reserve is already used or is itself excluded, the area runs with fewer questions. A reserve from another area is never used. (The draft allowed it. It was removed because it would change the area balance of the estimate.)

## 6. Systems

Five systems. All run locally.

| # | System | Model and revision | Quantisation | Query text | Document text |
|---|---|---|---|---|---|
| 1 | BM25 | Own code. k1 = 1.5, b = 0.75. No stemming, no stop words | none | the query, tokenised | title, a space, abstract |
| 2 | multilingual-e5 | `intfloat/multilingual-e5-base`, revision `d128750`, 768 dimensions | float32 | `query: ` + query | `passage: ` + title + `. ` + abstract |
| 3 | BGE | `BAAI/bge-m3`, revision `5617a9f`, dense vector only, 1,024 dimensions | float32 | the query, no prefix | title + `. ` + abstract |
| 4 | EmbeddingGemma 2 (general file) | `ggml-org/embeddinggemma-2-GGUF`, revision `6ea3e3a`, text encoder, 768 dimensions | Q8_0 (primary), BF16 | `task: search result \| query: ` + query | `title: ` + title + ` \| text: ` + abstract |
| 5 | EmbeddingGemma for Biomedicine (biomedical file) | `ggml-org/embeddinggemma-biomed-GGUF`, revision `4015515`, text encoder, 768 dimensions | Q8_0 (primary), BF16 | same as system 4 | same as system 4 |

Rules that apply to all systems:

- BM25 parameters are fixed now and are not tuned.
- Prefixes are the ones each model's own card recommends for search. They are fixed now.
- Dense vectors are L2-normalised. The score is the dot product. Search is exact over the whole corpus. No approximate index is used.
- Full 768 dimensions are used for both Gemma files. No truncation of vector length.
- Queries are given to every system exactly as written, after Unicode NFC normalisation. No translation and no transliteration.
- The two Gemma files are run through the same software, with the same settings, on the same machine.

Multilingual capability: multilingual-e5-base, BGE-M3 and both Gemma models are described as multilingual by their developers. BM25 has no cross-language ability and is expected to fail on Devanagari queries. It is included as the lexical gauge.

### 6.1 Text fields indexed

Primary: title plus abstract. This is how a real index is built and it is the document format each model card describes.

The risk is title copying: a question that repeats the title would be answered by any system. This is controlled at the question, not at the index (section 9). The drafting model is given the title as well as the abstract. It is told not to ask about the title, and the copy and overlap checks count title words.

Secondary, prespecified: abstract only. The whole analysis is repeated on an index without titles (for the Gemma files the document text is `title: none | text: ` + abstract; for multilingual-e5 `passage: ` + abstract; for BGE and BM25 the abstract alone). BM25 document frequencies, document lengths and the average length are computed again for this index. Both indexes are reported. If the two disagree in direction for the primary comparison, the report says so in its first paragraph of results. The different formats mean a secondary comparison between systems may partly reflect formatting. No separate analysis of formatting is planned.

### 6.2 Truncation

- Corpus abstracts are 80 to 700 words.
- multilingual-e5-base accepts at most 512 tokens, counted by its own tokeniser and including the prefix and special tokens. Longer inputs are cut at the right-hand end. Counted before the freeze from the documents alone: 3,379 of the 8,952 documents (38%) are over the limit with titles and 2,516 without. So this system sees only the first part of many abstracts, and its results are read with that in mind. The number of documents and the number of targets that were cut are reported in the first paragraph of any result that involves this system.
- BGE-M3 and both Gemma files are run with a limit of 2,048 tokens, counted by each model's own tokeniser and including the prefix and special tokens. An input over the limit is cut at the right-hand end and counted. The count is expected to be zero.
- Questions are at most 50 words. The token count of every query is recorded for every system, and the number over any limit is reported. It is expected to be zero.

### 6.3 Run of record

Two runs on two machines can give dense scores that differ in the last digits. So one run is the run of record.

- One machine, named in the freeze manifest with its processor, operating system and library versions (the software lock file).
- Gemma files: llama-cpp-python, processor only (no GPU layers), one text per call so that padding cannot affect a vector, mean pooling as set in the files' own metadata, vectors stored in 32-bit floating point. All 768 output values are read; the library's ordinary embedding call returns only the first 512 for these files, so the scoring code reads the full output itself and a test checks the length.
- multilingual-e5-base and BGE-M3: sentence-transformers, processor only, 32-bit floating point, one text per call, each model's own pooling and tokeniser at the pinned revision.
- Ten processor threads, recorded in the run log. The run is expected to take about six hours.
- Every score is written to a file: BM25 rounded to 9 decimal places, dense scores rounded to 6 decimal places. Ranks, ties and every metric are computed from these files and from nothing else (statistical specification, sections 2 and 3).
- The score files are checksummed straight after the run. Both statistical implementations read the same files. Checking the scoring code is a separate task from checking the statistics: the scoring code is tested against small reference cases with known answers before the freeze.

### 6.4 What is known about the two Gemma files

Read from the files' own headers on 18 December 2026:

- Both: architecture `gemma-embedding2`, 24 blocks, 413 tensors, output length 768, pooling type 1 (mean), the same tokeniser family, quantisation file type Q8_0.
- The biomedical file declares one base model: EmbeddingGemma 2, organisation Google, `https://huggingface.co/google/embeddinggemma-2`.
- Both conversions were published by the same community organisation. The general file's card says it was converted automatically. How the biomedical file was converted is not stated in the material read.
- Not known: the full training data and training procedure of the biomedical model; its training cutoff; whether the two conversions used the same converter version.

## 7. Outcome measures

For one query and one system, every document in the corpus gets a score. Higher is better. The target's rank is defined in section 8.

- Reciprocal rank at cutoff 10, RR@10: 1 divided by the rank if the rank is 10 or better. Zero if the rank is worse than 10 or the target is not retrieved.
- MRR@10: the mean of RR@10 over the queries. This is the primary outcome.
- Recall@1, Recall@5, Recall@10: the share of queries whose target has rank 1, 5 or 10 or better.
- The corpus-wide rank of the target is recorded for every query and system, whatever its value. The uncut reciprocal rank (1 divided by the corpus-wide rank) is reported as a secondary outcome.

Why a cutoff of 10. A searcher or a retrieval-augmented system reads the top few results. A target at rank 40 and a target at rank 4,000 are both failures in use, yet the uncut reciprocal rank gives them different small scores that add noise. A cutoff of 10 also matches Recall@10 and is a common convention.

What the cutoff costs. Differences among ranks beyond 10 are ignored. The measure is also uneven near the cutoff: moving from rank 11 to rank 10 adds 0.10, while moving from rank 10 to rank 9 adds about 0.011. A mean difference in RR@10 therefore mixes two things: finding the target at all within ten, and ordering it better once found. The report separates them with a table of how often both files hit, both miss, and only one hits (statistical specification, section 5.5).

## 8. Ties

Ties are handled the same way for every system. Scores are compared after the rounding in section 6.3.

Let s be the target's score. Let g be the number of documents with a score strictly greater than s. Let m be the number of other documents with a score exactly equal to s.

- Primary rule (expected value under random tie-breaking): the target is equally likely to hold each rank from g + 1 to g + m + 1. Each metric is the mean of its value over those ranks. This is a fixed number, not a random draw. It does not depend on any ordering of the documents.
- Sensitivity rules, all reported for the primary comparison: the identifier rule (documents ordered by score, then by OpenAlex work number ascending, which was the draft's primary rule); the best case (rank g + 1); and the worst case (rank g + m + 1). Bounds on the difference between the two files combine one file's worst case with the other's best case.
- BM25 zero rule: a document that shares no term with the query has BM25 score 0. If the target's BM25 score is 0, the target is not retrieved. Its RR@10 and all Recall values are 0 under every rule, and its corpus-wide rank is recorded as "not retrieved". Without this rule a query matching fewer than ten documents could give credit to a target that matched nothing.

Why the primary rule changed. The draft ranked tied documents by identifier. Two critiques pointed out that identifier order is arbitrary and may follow ingestion date or source, so it could give or withhold credit for reasons unrelated to retrieval. The expected value removes that dependence. The identifier rule is kept as a sensitivity analysis so that the effect of the change is visible.

Three counts are reported for every system, language and index: targets with any tie; ties that touch ranks 1 to 10; and ties that cross the cutoff (g + 1 is 10 or better and g + m + 1 is worse than 10). A tie changes RR@10 between the best and worst cases exactly when it touches ranks 1 to 10, and changes the top-ten hit exactly when it crosses the cutoff, so no fourth count is needed. BM25 targets with score 0 are counted apart.

## 9. Questions

One question per target, in four versions. 600 final queries when all 150 targets survive.

Drafting. Questions are drafted by a Claude model through the Anthropic API. Claude is not a system under test and is not a Google model. The drafting prompt was tuned on the calibration set only, then frozen, then used once on the final and reserve targets. The drafting model was given the title and the abstract.

Requirements given to the drafting model:

1. The question asks about a finding or fact stated in the abstract body, not the title.
2. It can be answered from that abstract alone.
3. It is specific enough to identify that abstract among thousands of medical abstracts.
4. It does not reuse four or more consecutive words from the title or the abstract.
5. Its content-word overlap with the target stays under a cap.
6. It reads like something a clinician or informed reader would ask. It does not mention "the study" or "the abstract" as if the reader had it open.
7. The four versions ask the same thing.

Mechanical checks, run by script on every question. No retrieval system is involved. The exact definitions of "word", "content word" and the stop list are in Appendix A.

| # | Check | Rule |
|---|---|---|
| 1 | Copy | In EN, HI-ROM and HINGLISH: no run of four or more consecutive words that also occurs in the title or in the abstract |
| 2 | Overlap cap | For the EN version: the share of the question's distinct content words that occur anywhere in title plus abstract must be at or under 0.50 |
| 3 | Script | HI-DEV: at least 60% of letters are Devanagari, the rest Roman. EN, HI-ROM, HINGLISH: Roman letters only |
| 4 | Length | EN 8 to 40 words. Other versions 6 to 50 words. EN ends with a question mark |
| 5 | Mixing level (revised) | The English share of HINGLISH is from 0.20 to 0.65, and at least 0.10 above that of HI-ROM. English share is the share of a version's words, numbers aside, that also occur in the EN version of the same question. The target document is not consulted |
| 6 | Near-duplicates | No two EN questions in the set have content-word Jaccard similarity of 0.60 or more |
| 7 | Source words (revised) | A HINGLISH, HI-ROM or HI-DEV version may contain at most 2 distinct content words or numbers that occur in the source title or abstract but not in the EN question |

What changed in checks 5 and 7, and why.

- Check 5 in the draft counted a word as English if it occurred in the English question or in the target. Two critiques showed the flaw: the target then decides whether a question passes a language check, and a version that borrows the target's words looks "more English". The measure now uses the English version only. The band was moved by a rule fixed on the calibration set: the calibration median of the measure fell from 0.44 to 0.41 when the source was removed, which rounds to 0.05, so the band moved from 0.25 to 0.70 down to 0.20 to 0.65. The measure is still a proxy. It misses English words that the English version does not use, and it counts a Hindi word as English if the same letters occur in the English version.
- Check 7 now counts numbers as well as words, and covers HI-DEV (its Roman-letter words and its digits). No existing question fails because of this extension.
- These changes were made after the final questions were drafted. The draft protocol forbade changing a check at that point. The rule is broken here knowingly: the changes come from the critiques, no retrieval result on any final question exists, and no question text was changed. Three more final questions are flagged as a result (F063, F093, F146), making 15. It is listed as deviation D1 in the change log.

Why there is no separate overlap cap on the three non-English versions. Check 7 ties each of them to the English version: none may hold more than two source terms that the English version lacks. The English version is capped by check 2. The number of source terms in every version is recorded and reported by condition. In the current drafts the mean number of source terms per question is 4.04 (EN), 4.09 (HINGLISH), 1.17 (HI-ROM) and 0.13 (HI-DEV). English and Hinglish carry the same amount of source vocabulary. The two Hindi conditions carry much less, as translation makes unavoidable, and this is a reason for caution when conditions are compared (limitation 5).

A question that fails a check was redrafted once with the same frozen prompt, and the failure was recorded. If it failed again it goes to the founder, flagged.

Human review. The founder, who is not a clinician and not a Hindi linguist, reviews every question for four things: answerable from the abstract; unambiguous; the four versions mean the same; the Hindi, Romanised Hindi and Hinglish read as a person would type them. He sees the target, so the review is not blinded. He may edit.

Rules for edits:

1. After his edits all seven checks are run again on the edited text. Every check must pass. There are no exceptions. (The draft named only four of the checks here. That was an error.)
2. A question that cannot be made to pass all seven is excluded under rule E4.
3. Every edit is logged with the text before and after, the reviewer's reason in a few words, and every check measure before and after: overlap, longest copied run, English share, and source terms in each version.
4. An edit that raises the English overlap, or adds a source term to any version, is marked in the log and counted in the report, even when the question still passes.

The questions are never selected or edited using any retrieval result.

Independent review. No clinician or Hindi linguist reviews the questions before the freeze. All three critiques asked for this. On 18 December 2026 the founder decided that independent clinical and linguistic review is not a required step for this exploratory retrieval study, and that its absence must be disclosed plainly. It is the largest unresolved weakness of the study and is stated as such (limitations 2 and 3). If the founder later arranges an independent review of a sample, it is reported as a post hoc addition, and no question is changed because of it.

## 10. Exclusion rules for questions

Written before drafting. Applied before any retrieval system is run on the final set. Never applied afterwards.

A final target is excluded, and replaced by the same area's reserve under section 5, only if one of these holds:

- E1. The target abstract is defective: not English, not about human medicine, a retraction or correction notice, or garbled or cut-off text.
- E2. The abstract states no specific finding or fact that a question could be written about.
- E3. The founder judges that no question about this abstract can be made answerable and unambiguous by editing.
- E4. The question fails any mechanical check after one redraft and after the founder's edit.
- E5. The four versions cannot be made to mean the same thing.

The order of work is fixed: (1) founder review and edits in sampling order; (2) checks on the edited text; (3) exclusions; (4) the same area's reserve, if unused, goes through steps 1 to 3 and takes the excluded question's place in the sampling order; (5) if the reserve is also excluded, the area has one question fewer.

E3 and E5 rest on one person's judgement. Each exclusion is recorded before any system is run, with its rule and a one-line reason, and the list is published. Exclusions are counted in the report by rule, clinical area and document type, so that a pattern in what was removed can be seen.

If exclusions leave an area with fewer than 10 questions, the study runs with fewer than 150 and says so. No new targets are sampled.

After the freeze no question is removed, replaced or reworded for any reason. Every frozen question is analysed.

## 11. Calibration set: what it may and may not be used for

The 30 calibration targets are separate from the final and reserve targets and are never analysed with them.

Allowed uses:

- Tuning the wording of the drafting instructions.
- Setting the overlap cap and the mixing band.
- Checking difficulty: running BM25 and one small embedding model (multilingual-e5-small, which is not one of the five study systems) on the calibration questions against the full frozen corpus.
- Testing that the code runs.

Forbidden:

- Any use of a retrieval result on a final or reserve question before the freeze. No retrieval system of any kind is run on final or reserve questions until the freeze is recorded.
- Choosing, dropping or rewording final questions to raise or lower any system's score.
- Changing the drafting prompt or the overlap cap after the final questions are drafted. (Checks 5 and 7 were changed once, as section 9 records. No further change to any check is allowed.)
- Running either Gemma file on calibration questions.
- Looking at where any final or reserve target ranks for a calibration question. Calibration searches run over the whole corpus, which contains the final targets. Only the ranks of the calibration targets and summary figures may be read. In the calibration already done, only those were written to the record.

Prespecified target band. Tuning stops at the first prompt version for which all of these hold on the 30 calibration questions as drafted, English version, BM25 on title plus abstract:

- MRR@10 is between 0.30 and 0.75 inclusive;
- Recall@1 is 0.70 or less;
- Recall@10 is 0.40 or more;
- multilingual-e5-small reaches Recall@10 of 0.50 or more on the English version;
- no more than 6 of the 30 questions fail a mechanical check before redraft.

At most four prompt versions are tried. Every version of the prompt and its calibration results are kept, including those that failed.

With 30 questions the band is only a coarse guard. One question is about 3 points of MRR. The band says the questions are not trivially easy and not impossible for a keyword search in English. It does not establish the difficulty of the final set, and it says little about the other three conditions or about the two Gemma files.

Overlap cap rule. The cap is the smallest multiple of 0.05 that at least 90% of the calibration questions from the frozen prompt satisfy, and never more than 0.80.

## 12. Primary comparison and multiplicity

Primary comparison: biomedical file minus general file, both at Q8_0, on RR@10, title plus abstract index, expected-value tie rule.

Why Q8_0 is primary. It is the small format a person would run on a laptop or phone, which is the setting these models are made for. BF16 is the secondary quantisation and the whole primary analysis is repeated on it.

Test and interval. One method gives both: a studentised bootstrap of the area-weighted mean difference, resampling questions within clinical areas (statistical specification, section 5). The draft's sign-flip test and percentile interval are kept as a sensitivity analysis.

Why the test changed. All three critiques said the same thing: the sign-flip test assumes the differences are symmetric about zero, which is more than "the mean is zero". A simulation on made-up data confirmed it matters at this sample size. When a few questions carry large differences in one direction and many carry small differences in the other, with a true mean of zero, the sign-flip test rejected in 8% to 19% of studies where 5% is intended. The studentised bootstrap rejected in 5% to 7%. No method tested was safe when the large differences are so rare that a sample of 150 often contains none (about 20% false rejections for every method). That case is stated as a limitation and the report carries a plain statement of how much an unseen rare event could move the result (statistical specification, section 5.5).

Multiplicity. Holm's method over the four language conditions, two-sided, family-wise level 5%. Every condition gets a formal decision.

Why the fixed sequence was dropped. The draft tested Hinglish first and stopped at the first non-significant result. Two critiques objected: the research question treats the four conditions alike and makes no prediction, yet a non-significant Hinglish result would have left the other three with no formal answer. In simulation, when a true difference existed in English and Devanagari Hindi only, the fixed sequence detected it in under 1% of studies and Holm in 53% to 63%. The price is lower power for Hinglish itself: 50% against 64% in one simulated case, 57% against 77% in another. This is a choice about priorities. The founder approved Holm's method across all four conditions on 18 December 2026.

Conservative companion. Every summary of the primary result also shows a bounded-difference interval (statistical specification, S11). It needs no assumption about the shape of the differences and stays valid in the rare-event cases where the primary method does not. It is about plus or minus 0.22 wide at 150 questions, so it will usually include zero even when the primary analysis rejects. Both are shown so that a reader can see how much of a finding rests on the assumption that rare large differences are not driving it.

## 13. Secondary and exploratory analyses

Secondary (prespecified, reported whatever they show, not used to claim a confirmed effect):

- S1. Recall@1, Recall@5, Recall@10 for the primary comparison, per language.
- S2. Interaction: whether the mean difference between the two files differs across the four conditions.
- S3. The biomedical file against each of BM25, multilingual-e5-base and BGE-M3, per language.
- S4. Quantisation: BF16 against Q8_0 within each Gemma file, and the primary comparison repeated at BF16.
- S5. Abstract-only index: the primary comparison repeated.
- S6. Tie sensitivity: the primary comparison under the identifier rule, the best case and the worst case.
- S7. Uncut reciprocal rank: the primary comparison repeated with no cutoff.
- S8. Absolute performance of every system in every language, with intervals.
- S9. Near-neighbour sensitivity: the primary comparison with the tenth of targets that have the closest neighbour in the corpus left out.
- S10. Method sensitivity: the primary comparison with the draft's sign-flip test and with percentile and BCa intervals.

Exploratory (labelled as such; hypothesis-generating only):

- X1. Results by lexical overlap band of the English question.
- X2. Results by document type and by clinical area.
- X3. Results by measured English share of the Hinglish and Romanised Hindi versions.
- X4. Reading of failures: questions where the two Gemma files differ most, with a note on whether a document ranked above the target answers the question equally well.
- X5. Whether targets cut by the 512-token limit behave differently for multilingual-e5-base.
- X6. Results by publication year of the target, in three bands, as a weak check on training exposure.
- X7. Results by whether the question shares a rare term or a number with its target.

No other analysis is presented as planned. Anything added later is labelled "post hoc".

## 14. Freeze procedure

Nothing is run on the final questions until all of this is done.

1. This protocol and the statistical specification, as revised after the critiques, are read and accepted by the founder.
2. The founder finishes his review. His edits are merged and logged. All seven mechanical checks pass on every question kept.
3. Exclusions under section 10 are applied and recorded. Reserves are brought in.
4. The analysis code is written and tested on the calibration set and on simulated data only. The scoring code passes its reference cases.
5. The near-neighbour list for S9 is produced from documents only. Both statistical implementations pass their tests and agree with each other on made-up inputs and on the calibration set (statistical specification, section 12).
6. A freeze manifest lists the SHA-256 checksum of: the corpus; the target lists; the final question file; the edit log and exclusion list; this protocol; the statistical specification; the analysis and scoring code; the model weight files; the software lock file; the near-neighbour list; the agreement report of the two implementations; the operator log of the critiques.
7. The manifest is committed to the local git repository in one dated commit. The commit hash is written into `FREEZE.md`.
8. Publication decision. Made on 18 December 2026, before any system was run and without knowledge of any result: the founder committed to publishing the research whether the results are positive, negative or inconclusive, subject to licensing and research integrity requirements. The decision is copied into `FREEZE.md`. "Subject to licensing" means that material the study has no right to redistribute (abstract texts not confirmed for reuse, model weights) is replaced by identifiers and a rebuild script. "Research integrity requirements" means that an error found in the work is corrected and disclosed before or with publication. Neither phrase allows withholding the study because of what it found.
9. Outside timestamp. Approved by the founder on 18 December 2026. The SHA-256 of the freeze manifest, and nothing else, is sent to a public timestamping service (OpenTimestamps calendar servers), and the receipt file is kept in the repository. A checksum cannot be turned back into the documents and reveals nothing about them. No private document, file name or description is sent. If the service cannot be reached, the founder is told and may instead post the checksum publicly himself; the run does not start until one of the two is done.
10. The founder approves the freeze in writing in `FREEZE.md`.
11. Only then are the five systems run, once.

## 15. Stopping and deviation rules

- If the corpus licence position or any model's terms are found not to allow the planned use, work stops on that item until the founder decides.
- If API spending reaches US$4.50, drafting stops. The cap is US$5.
- Exposure before the freeze. If a retrieval result on a final or reserve question is seen by anyone before the freeze, the event is recorded with what was seen. Every question whose result was seen is excluded. It is replaced by the same area's reserve if that reserve is unused and was not itself seen. Otherwise the area has one question fewer. No targets are redrawn. Nobody decides anything case by case.
- If the two Gemma files cannot both be run at the same quantisation, the primary comparison is not run and the founder is told.
- Any change to this protocol after the freeze is a deviation. Each is listed in the report with its date, its reason, and whether results had been seen.
- The systems are run once. A system is run again only for a fault on the list in the statistical specification, section 9. An unexpected or unwelcome result is never a fault. The faulty output is kept and listed.
- If the study is stopped at any point after the freeze, the fact and the reason are recorded and published.

## 16. What will be published, and limitations

By the founder's commitment of 18 December 2026 (section 14), all of this is published whatever the result, subject to licensing and research integrity requirements: this protocol and the statistical specification with their history; the three critiques and the decisions on them; the corpus identifiers and the rebuild script (and the texts only if redistribution is confirmed); the target lists and seeds; every question in four versions, with the founder's edits and the edit log; the exclusion list; every version of the drafting prompt and the calibration results; the stored score files or the per-query rank of the target for every system; all primary, secondary and exploratory results including null and unfavourable ones; all deviations; code; and a table of AI involvement.

Limitations, to be stated in every output. The first four go in the first paragraph of any summary.

1. Known-item retrieval does not establish comprehensive medical relevance, clinical validity or patient safety. A system can rank the target first and still be a poor medical search tool. A system can miss the target and return an equally good document.
2. The questions are machine-drafted. They are reviewed by one founder who is not a clinician and not a Hindi linguist, and who can see the target. No clinician checked that they are answerable, specific or sensible. No independent reader checked the Hindi, Romanised Hindi or Hinglish. They are not clinically or linguistically validated.
3. The questions are translations and adaptations of English questions written from English abstracts. They are not questions that Hindi speakers asked unprompted. Romanised spelling and mixing vary between writers, and these represent one drafting model and one reviewer. The results may not carry over to real Hindi or Hinglish searching.
4. The result is a difference between two model files. The biomedical model's training data is described only in part. Some target abstracts, or synthetic questions like these, may have been in it; its developer reports a retrieval benchmark built from PubMed with synthetic questions. The comparison cannot separate what the model learned about medicine from what it may have seen of these documents. Nor is it shown that biomedical training is the only difference between the two files.
5. Questions written from a document share vocabulary with it. The checks reduce this but do not remove it. Rare terms, drug names and numbers identify a document far better than ordinary words, and the checks count all words alike. English and Hinglish versions carry more of the source's vocabulary than the two Hindi versions. A difference between conditions may partly be a difference in shared vocabulary.
6. The drafting model has its own style, and may have seen some of these abstracts in its own training. The benchmark may favour systems that match that style.
7. The questions were tuned to a chosen difficulty for keyword search in English, and they paraphrase strongly, often into lay words. They are harder for keyword search by construction and may be unlike what a specialist would type.
8. With 150 questions, only a fairly large difference can be detected. A result that is not significant means "not detected at this size", not "no difference". The statistical method can be misled if large differences are very rare (statistical specification, sections 5.5 and 10).
9. The corpus is open-access CC BY abstracts from 2015 to 2025 in 15 areas, tagged by automated tools. It is not a sample of all medical literature. Each area has equal weight in the result, which is not how often the areas occur in practice.
10. The models are community GGUF conversions at two quantisations, run through one software library on one machine. Results may differ for the official weights or other runtimes.
11. Each question has one credited document. Near-duplicate removal used a word-set rule. Documents that say nearly the same thing in different words remain, and each counts as a miss if ranked above the target.
12. The licence of each abstract rests on an automated field in OpenAlex, audited on a sample only.
13. This protocol, the questions and the analysis were prepared by AI systems under one person's direction, with critique from other AI systems. Agreement among AI systems is not evidence.

## 17. Calibration outcome

Added on 18 December 2026 after calibration and before any final or reserve question was drafted. Full record: `calibration/README.md`. The last four bullets were added with this revision.

- Prompt versions tried: 2, of a maximum of 4.
- Version 1 did not meet the band. BM25 on the English calibration questions had MRR@10 of 0.79 and Recall@1 of 0.70, and 8 of 30 questions failed a mechanical check. The questions were too easy for keyword search.
- Version 1 also showed a leakage path that the protocol had not foreseen. The Hinglish versions were easier for keyword search than the English ones (MRR@10 0.96 against 0.79), because the drafting model took the abstract's technical English for the Hinglish version while paraphrasing the English version.
- Version 2 met every condition of the band. BM25 English: MRR@10 0.39, Recall@1 0.33, Recall@10 0.57. The small gauge model reached English Recall@10 of 0.87. Two of 30 questions failed a mechanical check as the checks then stood. BM25 Hinglish: MRR@10 0.46.
- Tuning stopped at version 2, as the rule in section 11 requires. The prompt was frozen. SHA-256 of the frozen prompt: `2070fb15986ef72c930614cc66c6882f10e2c70f10b4471fa3008c0b7e45fa58`. Version 2 already told the model to take the English words of the Hinglish version from its own English version. The prompt has not changed since it was calibrated.
- Overlap cap, by the rule in section 11: 0.50. 27 of the 30 calibration questions are at or under it.
- Check 7 was added at this point, because of the leakage path found in version 1. It filters questions. It did not change the prompt.
- Drafting settings: model `claude-sonnet-5-5`, effort low, at most 1,500 output tokens, one call per target, structured output.
- The calibration figures above describe the 30 questions as drafted. With the final checks applied, 24 of the 30 pass. On those 24, BM25 English MRR@10 is 0.28 (Recall@1 0.21, Recall@10 0.50). That is 0.02 below the floor of the band, on 24 questions where one question is 4 points. The band was a rule for stopping prompt tuning and was applied as written. It is reported here so that nobody reads the band as a guarantee about the questions that pass the checks.
- The gauge model on the same 24, MRR@10: English 0.53, Hinglish 0.44, Devanagari Hindi 0.41, Romanised Hindi 0.08. Romanised Hindi may be close to the floor for the study's models too. If both Gemma files miss most Romanised Hindi targets, a result of "no difference detected" in that condition will mean little, and the report will say so using the expected count of questions where neither file has the target in the top ten (statistical specification, section 5.5).
- No new calibration round was run after the critiques. One critique asked for it. The calibration targets are fixed, the prompt is unchanged, and the changes to checks 5 and 7 flag three more questions without changing any text.
- A consequence to keep in mind when reading results: the frozen questions paraphrase strongly. They often use lay words where the abstract uses technical terms.

## Appendix A. Definitions used by the mechanical checks

Reference code: `src/checks.py`. Python 3.9, whose Unicode tables are version 13.0.0.

- Word (token): the text is lower-cased with Python's `str.lower()`, then split into maximal runs of characters whose Unicode general category starts with L (letter), N (number) or M (mark). Hyphens, apostrophes, decimal points and all other characters separate words. So "HbA1c" is one word, "5.2" is two words ("5" and "2"), and "follow-up" is two words.
- Number: a word made only of digits.
- Content word: a word that is not in the stop list, is not a number and is longer than one character.
- Check 1: longest run of consecutive words of the version that occurs as consecutive words in the title, or in the abstract. Fails at 4 or more. Runs of up to 7 are measured.
- Check 2: distinct content words of the EN version that occur anywhere in title plus abstract, divided by the number of distinct content words of the EN version. Repeated words count once. If the EN version has no content word the value is 0.
- Check 3: letters are characters that are alphabetic or marks. Devanagari is the block U+0900 to U+097F. Roman means ASCII letters. Any other letter fails every version.
- Check 4: words are counted by splitting on white space.
- Check 5: the words of the version that are not numbers; the share of them, counting repeats, that occur in the set of words of the EN version.
- Check 6: Jaccard similarity of the sets of distinct content words of two EN questions.
- Check 7: distinct words of the version that occur in the source (title plus abstract) and not in the EN version, and that are content words or numbers.
- Source terms of a version (recorded, not a check): distinct words of the version that occur in the source and are content words or numbers.

Stop list (143 distinct entries, used exactly):

a an the of in on at to for from by with without and or but nor so than then that this these those is are was were be been being am do does did done has have had having will would shall should can could may might must it its their there here they them he she his her we our you your i me my who whom whose which what when where why how as if not no yes also only more most less least very much many few some any all each both either neither such same other into over under between among after before during about against per via within across up down out off again further study studies trial trials patient patients participant participants group groups compared comparison versus vs result results effect effects significant significantly associated association

## Appendix B. Questions the critiques addressed to human experts

None has been sent. Sending any of them is the founder's decision. The full wording is in the three critique files in `assignments/round1_protocol_critique/replies/`.

| Kind of expert | What they would settle |
|---|---|
| Statistician | Whether the studentised bootstrap is the right primary method for 150 bounded, discrete differences with many zeros; whether Holm or a fixed sequence fits the aims; whether the joint test of interaction is sound; how to treat equal allocation across areas |
| Clinicians in the areas covered | Whether each question is answerable from its source, specific, and clinically sensible |
| Bilingual Hindi and English clinician | Whether the four versions carry the same medical meaning and level of detail |
| Hindi sociolinguist or native-speaker panel | Whether the Hindi, Romanised Hindi and Hinglish read as real typed queries; whether the borrowed-word and mixing rules are coherent; how to measure mixing without the proxy |
| Information retrieval researcher | How to weigh rare terms and numbers as identifiers of a known target |
| Embedding-model or inference engineer | Whether the two Gemma files share the claimed lineage and comparable conversion; whether the run of record is reproducible |
| Bibliometrician | How accurate the OpenAlex type, language and licence fields are for this corpus |
| Intellectual-property lawyer | Licences of the abstracts, the model terms, and what may be published |
