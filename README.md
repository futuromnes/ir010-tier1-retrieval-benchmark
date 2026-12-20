# Medical literature retrieval in English, Hindi, Romanised Hindi and Hinglish: code

Code for the study "Medical Literature Retrieval in English, Hindi, Romanised Hindi and Hinglish: A Frozen-Protocol Benchmark of General and Biomedical Embedding Models" (Pankaj Upadhyay, Impossible Research).

Status: version 1.0. The paper is a preprint and has not been peer reviewed.

- Archive with everything (questions, raw scores, analysis outputs, audit records, manuscript): Zenodo, DOI 10.5281/zenodo.25441545 (https://doi.org/10.5281/zenodo.25441545)
- Dataset (150 questions in four versions): in the Zenodo archive, folder `questions/`. A copy on Hugging Face may follow.
- Project page: to follow on https://impossibleresearch.org

## What the study found

A known-item retrieval benchmark: 150 medical questions, each in English, Hindi (Devanagari), Romanised Hindi and Hinglish, each written from one target among 8,952 open-access English abstracts. The primary comparison, a biomedical against a general file of the same embedding model family, detected no difference in any of the four conditions after Holm's correction. "Not detected" at 150 questions does not mean the two files perform the same.

Results are specific to this constructed benchmark. Different phrasing, grammar, spelling, transliteration, and active or passive voice may produce different retrieval outcomes. The questions were drafted by an AI model and reviewed by one native Hindi speaker who is not a clinician. Nothing here is clinically validated.

## What is in this repository

| Folder | Contents |
|---|---|
| `code/` | The code as frozen before the run, byte for byte (one line of `code/src/api_key.py` aside), plus the few programs written after the freeze. `POST_FREEZE_CHANGES.md` says which is which |
| `code/src/retrieval/` | Scoring: BM25, the dense systems, ranks and ties, the run guard, and their tests |
| `code/analysis/py/`, `code/analysis/js/` | The statistical analysis, implemented twice from one written specification, in Python and in JavaScript, by instances of the same AI system. Agreement between them is a check on programming errors, not independent validation |
| `portable/` | Post-freeze helpers: run the analysis from the released scores in one command, assemble and check a rebuilt corpus, run the scoring guard on another machine. Guide: `portable/README.md` |
| `protocol/` | Protocol v1.0, statistical specification v1.0, change log, the freeze record, the freeze manifest with its timestamp receipt, and what the timestamp does and does not show |
| `inputs/` | The small input files the analysis reads beside the score files, and the checksums of the 14 score files |
| `models/` | Each system with its source, pinned revision, checksums, licence and input formats. No weights |

Not here: the 14 raw score files (218 MB, in the Zenodo archive), abstract texts (rebuild them from identifiers), model weights (obtain them from their sources; the biomedical model is under its developer's Health AI Developer Foundations terms).

## Reproduce the statistics

1. Download the Zenodo archive, which holds the score files, and unpack it.
2. From its top folder: `sh portable/run_analysis.sh`

Needs Python 3 with numpy and scipy, and Node (used: Python 3.9.6, numpy 2.0.2, scipy 1.13.1, Node 25.9.0). It verifies the score files, runs both programs and reports whether the released outputs are reproduced. `REPRODUCTION_TEST.md` records the test made before release. It was made on the author's machine; nobody else has run it yet.

To run the two programs by hand on any folder laid out as the specification describes (section 15):

```
python code/analysis/py/analyse.py INPUT_FOLDER OUTPUT_FOLDER
node code/analysis/js/analyse.mjs INPUT_FOLDER OUTPUT_FOLDER
python code/analysis/py/compare_outputs.py OUTPUT_A OUTPUT_B
```

## Score your own model on the frozen questions

The questions and identifiers are in the dataset repository. Rebuild the corpus (`portable/README.md`), score your system on the 600 queries against the 8,952 documents, write a score file in the format of specification section 15, and run the analysis on it. Report that your run is not part of the frozen study.

## Tests

`code/analysis/py/test_analyse.py`, `code/analysis/js/test.mjs`, and the tests in `code/src/retrieval/`. One guard test fails by design after the freeze, because it describes the state before it.

## AI involvement

The protocol, this code and both statistical programs were written by an AI assistant (Anthropic Claude) under one person's direction. No statistician has reviewed the specification. The full account is in the paper.

## Two exceptions to what the protocol promised

Two things the protocol promised are released in a reduced form, by the author's decision of 20 December 2026. (1) The raw replies of the three AI systems that critiqued the draft protocol are not in this release, because those providers' terms on republishing chat outputs were not confirmed. The consolidated record of every finding and the decision on it is published (`05_round1_review_consolidated.md` in the Zenodo archive), with the change log. The raw replies are kept privately; their checksums are in the freeze manifest, and they can be shown to an editor or auditor. (2) For targets whose abstract is not confirmed as CC BY at Crossref, the drafting model's one-sentence `source_fact` and `answer` text is replaced by `[withheld: source licence not confirmed]` in every public file. The questions themselves, in all four versions, are released for every target. The unaltered frozen files are kept privately by the author with their checksums and can be shown to an editor or auditor.

## Licence and citation

Code: Apache License 2.0 (`LICENSE`). Documents in `protocol/`: CC BY 4.0. Approved by the author on 20 December 2026. See `LICENSING.md`. To cite, use `CITATION.cff`.
