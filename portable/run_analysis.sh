#!/bin/sh
# Post-freeze convenience file (20 December 2026). Not part of the frozen protocol. Changes no number.
# Runs both frozen statistical programs straight from this pack, on the released score files, and
# compares the result with the released outputs. Needs no corpus, no model and no original folder layout.
#
#   sh portable/run_analysis.sh [OUTPUT_FOLDER]
#
# Run it from the top folder of the pack. Needs: python3 with numpy and scipy (versions used:
# Python 3.9.6, numpy 2.0.2, scipy 1.13.1; see code/requirements.lock) and node (version used: 25.9.0).
# Set PYTHON or NODE to choose the interpreters. Each program takes several minutes.
set -e
PACK="$(pwd)"
[ -f "$PACK/scores/BM25__TA.tsv.gz" ] || { echo "Run this from the top folder of the pack."; exit 1; }
OUT="${1:-$PACK/reproduced}"
PYTHON="${PYTHON:-python3}"
NODE="${NODE:-node}"
IN="$OUT/input"
mkdir -p "$IN/scores" "$OUT/py" "$OUT/js"
# The frozen programs read one input folder (statistical specification, section 15). Build it by copying.
cp "$PACK"/scores/analysis_inputs/* "$IN/"
cp "$PACK"/scores/*.tsv.gz "$IN/scores/"
( cd "$IN/scores" && shasum -a 256 -c "$PACK/portable/score_file_checksums_basenames.txt" ) > "$OUT/score_checksum_check.txt" 2>&1 \
  || { echo "A score file does not match its recorded checksum. See $OUT/score_checksum_check.txt"; exit 1; }
echo "score files match their recorded checksums"
"$PYTHON" "$PACK/code/analysis/py/analyse.py" "$IN" "$OUT/py" > "$OUT/py_stdout.txt" 2>&1
echo "Python program finished"
"$NODE" "$PACK/code/analysis/js/analyse.mjs" "$IN" "$OUT/js" > "$OUT/js_stdout.txt" 2>&1
echo "JavaScript program finished"
"$PYTHON" "$PACK/code/analysis/py/compare_outputs.py" "$OUT/py" "$OUT/js" > "$OUT/agreement_py_vs_js.txt" 2>&1 || true
tail -1 "$OUT/agreement_py_vs_js.txt"
"$PYTHON" "$PACK/portable/compare_with_released.py" "$OUT" "$PACK/analysis_outputs/final" | tee "$OUT/comparison_with_released.txt"
