# Files in this pack that did not exist at the freeze, or differ from their frozen form

20 December 2026. The freeze is the manifest `protocol/FREEZE_MANIFEST.json` (SHA-256 `abc865333f1912a31bceb3f5982c5a5b41c197f57841cffbda43a0f8ce536c36`), built in git commit `50ebf4d` on 20 December 2026 at 01:47 IST, before any study system was run on any final question.

How this list was made: every file in the pack (the `manuscript/` folder aside, which is all post-freeze) was compared by SHA-256 with every file in that commit. A file that equals one of them byte for byte existed at the freeze and is unchanged; there are 130 such files, of which the ones named in the manifest are listed in `MANIFEST_CROSSCHECK.md`. Every other file is listed below, 126 in all, grouped by kind. For each group: when it was made, why, and whether it can affect any reported number.

Three things do not change, whatever else does:

- The freeze manifest is released unaltered. Changing one character would break its timestamp. It names six weight files by their paths on the author's machine.
- No frozen file was edited to make the pack portable. Frozen code is in `code/`, byte for byte, with one exception stated below (`code/src/api_key.py`, one line). The portable layer is in `portable/` and is separate.
- No question, model, statistical method or evaluation criterion was changed after the freeze. The deviations are in `protocol/10_results_report.md`, section 8, and in the manuscript.

The whole `manuscript/` folder (manuscript, supplement, figures, their build programs, the reference list) was written after the results were known. Its figure and build programs read the released analysis output and compute nothing new.

## Code written after the freeze, and one redacted frozen file

- When: 20 Dec.
- Why: Written because none existed (deviation 5): the run driver, the fault check, the covariates builder, the X7 program, the X4 listing program, the table writer. `analysis/js/testdata/make_testdata.mjs` is a test-data maker that was on disk but not committed at the freeze. `src/api_key.py` is a frozen file with one line redacted (it named a folder of an unrelated private project); the original's SHA-256 is `fb0594ffbafaae995049675dc76e974b28f821c30e570aab0610ecc8d7b5b0d4`.
- Can it affect a reported number? Run driver: it only calls the frozen scoring program, once per variant and index. Fault check: no, it reads and counts. Covariates builder, X7, X4: exploratory tables only. Table writer: it copies numbers from `results.json`; its output was reproduced. `api_key.py`: no, it is used only for drafting, which was finished before the freeze.

Files (8):

- `code/analysis/js/testdata/make_testdata.mjs`
- `code/analysis/make_report_tables.py`
- `code/analysis/x4_listing.py`
- `code/analysis/x7_identifying_terms.py`
- `code/run_of_record/fault_check.py`
- `code/run_of_record/run_all.sh`
- `code/src/api_key.py`
- `code/src/build_covariates.py`

## Portable layer

- When: 20 Dec, after the results.
- Why: Makes the pack usable on another machine without editing frozen files. See `portable/README.md`.
- Can it affect a reported number? No. These files copy, locate, compare and check. `score_portable.py` could affect the numbers of a future replication run only by pointing at different weight files, and the frozen checksums still refuse any file that differs.

Files (8):

- `portable/README.md`
- `portable/assemble_corpus.py`
- `portable/compare_with_released.py`
- `portable/corpus_metadata_full.jsonl.gz`
- `portable/restore_layout.sh`
- `portable/run_analysis.sh`
- `portable/score_file_checksums_basenames.txt`
- `portable/score_portable.py`

## Score files, their checksum list and the covariates file

- When: 20 Dec, the run of record and straight after it.
- Why: They are the results. The covariates file was built after the scores existed and before any analysis (deviation 5).
- Can it affect a reported number? They are the reported numbers' source. Nothing was changed after they were written; the checksum list was written by the run driver after each run.

Files (16):

- `scores/BGE__A.tsv.gz`
- `scores/BGE__TA.tsv.gz`
- `scores/BIO-BF16__A.tsv.gz`
- `scores/BIO-BF16__TA.tsv.gz`
- `scores/BIO-Q8__A.tsv.gz`
- `scores/BIO-Q8__TA.tsv.gz`
- `scores/BM25__A.tsv.gz`
- `scores/BM25__TA.tsv.gz`
- `scores/E5__A.tsv.gz`
- `scores/E5__TA.tsv.gz`
- `scores/GEN-BF16__A.tsv.gz`
- `scores/GEN-BF16__TA.tsv.gz`
- `scores/GEN-Q8__A.tsv.gz`
- `scores/GEN-Q8__TA.tsv.gz`
- `scores/analysis_inputs/covariates.tsv`
- `scores/score_file_checksums.txt`

## Run-of-record logs

- When: 20 Dec, written by the run.
- Why: Record of the run. Released as redacted copies where they held the home path or host name (`audit/REDACTION_LOG.md`).
- Can it affect a reported number? No. Redaction replaced paths and a host name only.

Files (43):

- `audit/run_of_record_logs/BGE__A.runlog.json`
- `audit/run_of_record_logs/BGE__A.stderr.txt`
- `audit/run_of_record_logs/BGE__A.stdout.txt`
- `audit/run_of_record_logs/BGE__TA.runlog.json`
- `audit/run_of_record_logs/BGE__TA.stderr.txt`
- `audit/run_of_record_logs/BGE__TA.stdout.txt`
- `audit/run_of_record_logs/BIO-BF16__A.runlog.json`
- `audit/run_of_record_logs/BIO-BF16__A.stderr.txt`
- `audit/run_of_record_logs/BIO-BF16__A.stdout.txt`
- `audit/run_of_record_logs/BIO-BF16__TA.runlog.json`
- `audit/run_of_record_logs/BIO-BF16__TA.stderr.txt`
- `audit/run_of_record_logs/BIO-BF16__TA.stdout.txt`
- `audit/run_of_record_logs/BIO-Q8__A.runlog.json`
- `audit/run_of_record_logs/BIO-Q8__A.stderr.txt`
- `audit/run_of_record_logs/BIO-Q8__A.stdout.txt`
- `audit/run_of_record_logs/BIO-Q8__TA.runlog.json`
- `audit/run_of_record_logs/BIO-Q8__TA.stderr.txt`
- `audit/run_of_record_logs/BIO-Q8__TA.stdout.txt`
- `audit/run_of_record_logs/BM25__A.runlog.json`
- `audit/run_of_record_logs/BM25__A.stdout.txt`
- `audit/run_of_record_logs/BM25__TA.runlog.json`
- `audit/run_of_record_logs/BM25__TA.stdout.txt`
- `audit/run_of_record_logs/E5__A.runlog.json`
- `audit/run_of_record_logs/E5__A.stderr.txt`
- `audit/run_of_record_logs/E5__A.stdout.txt`
- `audit/run_of_record_logs/E5__TA.runlog.json`
- `audit/run_of_record_logs/E5__TA.stderr.txt`
- `audit/run_of_record_logs/E5__TA.stdout.txt`
- `audit/run_of_record_logs/GEN-BF16__A.runlog.json`
- `audit/run_of_record_logs/GEN-BF16__A.stderr.txt`
- `audit/run_of_record_logs/GEN-BF16__A.stdout.txt`
- `audit/run_of_record_logs/GEN-BF16__TA.runlog.json`
- `audit/run_of_record_logs/GEN-BF16__TA.stderr.txt`
- `audit/run_of_record_logs/GEN-BF16__TA.stdout.txt`
- `audit/run_of_record_logs/GEN-Q8__A.runlog.json`
- `audit/run_of_record_logs/GEN-Q8__A.stderr.txt`
- `audit/run_of_record_logs/GEN-Q8__A.stdout.txt`
- `audit/run_of_record_logs/GEN-Q8__TA.runlog.json`
- `audit/run_of_record_logs/GEN-Q8__TA.stderr.txt`
- `audit/run_of_record_logs/GEN-Q8__TA.stdout.txt`
- `audit/run_of_record_logs/fault_check_after_run.json`
- `audit/run_of_record_logs/run_all.log`
- `audit/run_of_record_logs/step35_verify_before_run.txt`

## Outputs of the analysis

- When: 20 Dec, after the run.
- Why: Outputs of the two statistical programs, the agreement report, the tables, X7 and the X4 listing and notes. The X4 listing is a redacted copy (abstract openings removed).
- Can it affect a reported number? They are the reported numbers. Reproduced exactly from the score files on 20 Dec (`REPRODUCTION_TEST.md`), except X7 and X4, which need the corpus texts and were not rerun.

Files (13):

- `analysis_outputs/11_results_tables.md`
- `analysis_outputs/final/agreement_final.txt`
- `analysis_outputs/final/js/per_query.tsv`
- `analysis_outputs/final/js/results.json`
- `analysis_outputs/final/js_stdout.txt`
- `analysis_outputs/final/output_checksums.txt`
- `analysis_outputs/final/py/per_query.tsv`
- `analysis_outputs/final/py/results.json`
- `analysis_outputs/final/py_stdout.txt`
- `analysis_outputs/final/x4_listing.redacted.json`
- `analysis_outputs/final/x4_reading_notes.md`
- `analysis_outputs/final/x7_per_question.tsv`
- `analysis_outputs/final/x7_results.json`

## Audit files that are redacted copies, or records made after the freeze

- When: 18 to 20 Dec.
- Why: Redacted copies of files that existed at the freeze (calibration and test logs, operator checklist, review audit log), plus the guard check after approval, the per-question time summary and the redaction log itself.
- Can it affect a reported number? No.

Files (12):

- `audit/REDACTION_LOG.md`
- `audit/build_and_test_logs/calibrate_v1_stdout.txt`
- `audit/build_and_test_logs/calibrate_v2_cap_stdout.txt`
- `audit/build_and_test_logs/calibrate_v2_nocap_stdout.txt`
- `audit/build_and_test_logs/guard_check_after_freeze_2026-12-20.txt`
- `audit/build_and_test_logs/guard_tests_output.txt`
- `audit/build_and_test_logs/reference_cases_output_rerun_2026-12-18.txt`
- `audit/calibration_run_logs/BM25__A.runlog.json`
- `audit/calibration_run_logs/BM25__TA.runlog.json`
- `audit/critiques/00_operator_checklist.md`
- `audit/review/review_audit_log.redacted.jsonl`
- `audit/review/review_time_per_question.tsv`

## Per-query positions and the top 20 listing

- When: 20 Dec.
- Why: `per_query.tsv` is the reference program's output. `top20.tsv.gz` and `make_top20.py` were made for the release from the score files.
- Can it affect a reported number? `per_query.tsv` is an analysis output. The top 20 listing is not used by any analysis; it was checked against all 8,400 rows of `per_query.tsv`.

Files (3):

- `rankings/make_top20.py`
- `rankings/per_query.tsv`
- `rankings/top20.tsv.gz`

## Documents written or completed after the freeze

- When: 20 Dec.
- Why: `FREEZE.md` (the approval and later records were added after the manifest was built; it is not in the manifest by design), the timestamp receipt as upgraded and as first issued, the timestamp check, the after-run checklist, the results report with its corrections, the reproducibility report.
- Can it affect a reported number? No. `10_results_report.md` was corrected in four places of its narrative; `14_corrections_to_results_report.md` lists them. No statistical output was changed.

Files (8):

- `protocol/08a_execution_checklist_after_run.md`
- `protocol/10_results_report.md`
- `protocol/12_reproducibility_report.md`
- `protocol/14_corrections_to_results_report.md`
- `protocol/FREEZE.md`
- `protocol/FREEZE_MANIFEST.json.ots`
- `protocol/FREEZE_MANIFEST.json.ots.bak`
- `protocol/timestamp_verification.md`

## Convenience copies of the questions

- When: 20 Dec.
- Why: The 150 frozen questions joined with target metadata, as JSONL and TSV. The frozen file itself is `questions/frozen/frozen_candidate.jsonl`, unaltered.
- Can it affect a reported number? No. Text of every version was checked equal to the frozen file when they were made.

Files (2):

- `questions/questions_150_four_versions.jsonl`
- `questions/questions_150_four_versions.tsv`

## Corpus notes and metadata made for the release

- When: 20 Dec.
- Why: `REBUILD.md` and `corpus_metadata.tsv` (bibliographic metadata without abstract text).
- Can it affect a reported number? No.

Files (2):

- `corpus/REBUILD.md`
- `corpus/corpus_metadata.tsv`

## Model notes

- When: 20 Dec.
- Why: `MODELS.md`, written for the release from the weights list and the protocol.
- Can it affect a reported number? No.

Files (1):

- `models/MODELS.md`

## Top-level files of the pack

- When: 20 Dec.
- Why: README, datasheet, citation file, licences, licensing note, this file, the reproduction test, the release audit, the manifest cross-check and the checksum list.
- Can it affect a reported number? No.

Files (10):

- `CITATION.cff`
- `DATASHEET.md`
- `LICENSE-CODE-Apache-2.0.txt`
- `LICENSE-DATA-CC-BY-4.0.md`
- `LICENSING.md`
- `MANIFEST_CROSSCHECK.md`
- `README.md`
- `REPRODUCTION_TEST.md`
- `POST_FREEZE_CHANGES.md`
- `RELEASE_AUDIT.md`

## Licence safeguards applied on 20 December 2026

- When: 20 Dec, after the results, on the author's decision of that day.
- Why: (a) For targets whose abstract is not confirmed as CC BY, the drafting model's `source_fact` and `answer` text was replaced by `[withheld: source licence not confirmed]` in every public file. (b) The raw replies of the three AI critics were removed, because the providers' terms on republishing chat outputs were not confirmed; the consolidated record of every finding and decision stays. Both are exceptions to what the protocol promised to publish and are disclosed in the README.
- Can it affect a reported number? No. The statistical programs read the score files and the small input files beside them, not these fields. The analysis was rerun from the pack after the change and its outputs were byte-identical to the released ones. The questions in all four versions are unchanged.
- The unaltered frozen files are kept privately by the author with their checksums (`audit/REDACTION_LOG.md`) and can be shown to an editor or auditor.

Files that now differ from their frozen or earlier form (10):

- `analysis_outputs/final/x4_listing.redacted.json` (original: `analysis/final/x4_listing.json`)
- `questions/NOT_ANALYSED_calibration/v1/questions_draft.jsonl` (original: `calibration/v1/questions_draft.jsonl`)
- `questions/NOT_ANALYSED_calibration/v2/questions_draft.jsonl` (original: `calibration/v2/questions_draft.jsonl`)
- `questions/NOT_ANALYSED_reserve/raw_first_draft.jsonl` (original: `questions/raw_reserve/questions_draft.jsonl`)
- `questions/NOT_ANALYSED_reserve/reserve_questions.jsonl` (original: `questions/reserve_questions.jsonl`)
- `questions/as_drafted/final_questions_as_drafted.jsonl` (original: `questions/final_questions.jsonl`)
- `questions/as_drafted/raw_first_draft.jsonl` (original: `questions/raw/questions_draft.jsonl`)
- `questions/as_drafted/raw_redraft1.jsonl` (original: `questions/raw/questions_redraft1.jsonl`)
- `questions/frozen/edit_log.jsonl` (original: `questions/edit_log.jsonl`)
- `questions/frozen/frozen_candidate.jsonl` (original: `questions/frozen_candidate.jsonl`)

Files removed from the pack (4): the raw replies under `protocol/round1_critiques/replies_as_received/`. `MANIFEST_CROSSCHECK.md` lists them as withheld.

Note on counts: the figures in the opening paragraph of this file (130 unchanged files, 126 others) were taken before this section's changes. After them, 58 manifest files are byte-identical in the pack, 6 are present as redacted copies and 4 are withheld.
