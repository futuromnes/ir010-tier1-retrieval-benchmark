#!/bin/sh
# Rebuild the working layout that the programs expect, from this release pack.
#   sh code/restore_layout.sh /path/to/work
# Run it from the top folder of the pack. It only copies files. It downloads nothing and runs nothing.
# After it: put the rebuilt corpus at work/data/corpus.jsonl (corpus/REBUILD.md) and the model files
# where models/MODELS.md says. Then follow README.md, section "Rerunning".
set -e
W="$1"
[ -n "$W" ] || { echo "usage: sh code/restore_layout.sh /path/to/work"; exit 1; }
mkdir -p "$W/data" "$W/questions" "$W/models" "$W/run_of_record/scores" "$W/run_of_record/logs" "$W/analysis/final" "$W/docs" "$W/review" "$W/drafting"
cp -R code/src "$W/"
cp -R code/analysis/. "$W/analysis/"
cp code/requirements.lock "$W/"
cp code/run_of_record/run_all.sh code/run_of_record/fault_check.py "$W/run_of_record/"
cp corpus/corpus_ids.txt corpus/corpus_text_sha256.tsv corpus/corpus_manifest.json corpus/CHECKSUMS.sha256 "$W/data/"
cp corpus/targets_and_seeds.json "$W/data/targets.json"
cp questions/frozen/* "$W/questions/"
cp questions/as_drafted/final_questions_as_drafted.jsonl "$W/questions/final_questions.jsonl"
cp questions/drafting/* "$W/drafting/"
cp models/weights_manifest.txt "$W/models/"
cp protocol/FREEZE.md protocol/FREEZE_MANIFEST.json "$W/"
cp scores/*.tsv.gz "$W/run_of_record/scores/"
cp scores/score_file_checksums.txt "$W/run_of_record/"
cp scores/analysis_inputs/* "$W/run_of_record/"
cp analysis_outputs/before_freeze/near_neighbours.txt "$W/analysis/"
echo "Layout written to $W. The analysis can be rerun now from the stored score files. Scoring needs the corpus and the model files first."
