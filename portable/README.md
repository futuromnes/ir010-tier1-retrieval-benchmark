# Portable layer (post-freeze)

Everything in this folder was written on 20 December 2026, after the freeze and after the results were known. None of it is part of the frozen protocol, and none of it can change a reported number: the files here only locate, copy, compare or check. The frozen code is in `code/` and is not edited by anything here. `POST_FREEZE_CHANGES.md` at the top of the pack lists every such file.

| File | What it is for | Tested |
|---|---|---|
| `run_analysis.sh` | Runs both frozen statistical programs straight from the pack on the released score files and compares the result with the released outputs. One command, no original folder layout | Yes. `REPRODUCTION_TEST.md` |
| `compare_with_released.py` | The comparison used by `run_analysis.sh`: per-query files byte for byte, results value for value | Yes |
| `score_file_checksums_basenames.txt` | The recorded score-file checksums with the folder prefix removed, so that `shasum -c` can be run inside `scores/` | Yes |
| `restore_layout.sh` | Copies the pack into the folder layout the frozen programs expect. Downloads nothing, runs nothing | File placement, the table writer and the guard check were exercised from it |
| `assemble_corpus.py` with `corpus_metadata_full.jsonl.gz` | Turns the output of the frozen rebuild script into a corpus file in the exact frozen form, checks every document against its recorded checksum, and says whether the whole file is byte for byte the frozen corpus | Yes, with a stand-in for the download. The download from OpenAlex itself was not repeated |
| `score_portable.py` | Lets the frozen scoring program and its guard run on another machine: sets the biomedical weights folder from `IR010_BIOMED_DIR` and translates the author's two folder prefixes when the frozen guard reads the manifests. No checksum is changed or skipped | The guard path only (`--guard-only`), from a copied layout with weight files at new paths. Scoring through it has not been run |

## The analysis, from the pack

```
sh portable/run_analysis.sh            # writes ./reproduced
```

Needs Python 3 with numpy and scipy, and Node. Versions used: Python 3.9.6, numpy 2.0.2, scipy 1.13.1, Node 25.9.0. Under a minute on the author's machine. The last line says whether the released outputs are reproduced. The exploratory analysis X7, the X4 listing and the covariates file read the corpus texts, so they are not rerun by this command; their released outputs are in `analysis_outputs/final/` and `scores/analysis_inputs/covariates.tsv`.

## The corpus

```
sh portable/restore_layout.sh /path/to/work
cd /path/to/work
python src/rebuild_corpus_from_ids.py data/corpus_ids.txt rebuilt.jsonl      # frozen script; reads OpenAlex
python /path/to/pack/portable/assemble_corpus.py rebuilt.jsonl data/corpus.jsonl
```

If the last program reports the frozen checksum, the corpus is byte for byte the one that was scored. If it does not, it lists the documents that are missing or changed; read `corpus/REBUILD.md` before going on. OpenAlex records change over time, so some difference is to be expected sooner or later.

## The scoring guard and a replication run

1. Put the model files in place: the two general Gemma files in `work/models/embeddinggemma-2-gguf/`, the multilingual-e5-base and BGE-M3 snapshots under `work/models/hf-cache/hub/` as listed in `models/weights_manifest.txt`, and the two biomedical Gemma files in any folder, named in `IR010_BIOMED_DIR`. Sources and checksums: `models/MODELS.md`.
2. Install the versions in `code/requirements.lock`.
3. Check: `IR010_BIOMED_DIR=/your/folder python /path/to/pack/portable/score_portable.py --guard-only`. Every variant should be accepted. A file that differs from the freeze is refused with its name.
4. A replication run uses the same arguments as the frozen program, through the wrapper, with a new output folder. It is a replication, not the run of record.

## Limits that remain

- Scoring from this pack has not been run by anyone, on any machine. Only the guard check was exercised.
- The frozen run driver `code/run_of_record/run_all.sh` is kept as it was run. It begins by changing to a folder on the author's machine and uses macOS power commands. For a replication, call the scoring program once per variant and index through the wrapper instead.
- `code/src/freeze.py verify` checks six weight paths on the author's machine and will report them missing elsewhere. Use the guard check above.
- Dense scores can differ in late decimal places across processors and library builds. Compare positions of targets and final estimates, not checksums of score files. Keyword scores should match exactly.
- The reference cases and guard tests in `code/src/retrieval/` include one test that fails by design after the freeze (results report, deviation 3).
- Everything was tested on the author's machine only. No second person or machine has run any of it.
