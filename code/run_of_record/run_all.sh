#!/bin/zsh
# Run of record, IR-010 Tier 1 (checklist step 36). Each variant and index is scored once on the frozen
# question file. This script changes nothing in the method: it calls src/retrieval/score_run.py, which
# checks FREEZE.md, the founder's approval line and the manifest before it opens the question file.
# A job waits for mains power before it starts, so that a flat battery does not interrupt a run.
# A job that ends with an error is NOT run again here. It is logged as a fault for specification section 9.
cd /Users/pankajupadhyay/Research/ir010-retrieval-tier1 || exit 1
OUT=run_of_record
LOG=$OUT/logs
Q=questions/frozen_candidate.jsonl
echo "start $(date '+%Y-%m-%dT%H:%M:%S%z')" >> $LOG/run_all.log
for V in BM25 E5 BGE GEN-Q8 BIO-Q8 GEN-BF16 BIO-BF16; do
  for I in TA A; do
    while ! pmset -g batt | head -1 | grep -q "AC Power"; do
      echo "$(date '+%H:%M:%S') waiting for mains power before ${V} ${I}" >> $LOG/run_all.log
      sleep 60
    done
    echo "$(date '+%Y-%m-%dT%H:%M:%S%z') begin ${V} ${I}" >> $LOG/run_all.log
    caffeinate -i -s .venv/bin/python src/retrieval/score_run.py --variant $V --index $I --set final \
      --queries $Q --out $OUT > $LOG/${V}__${I}.stdout.txt 2> $LOG/${V}__${I}.stderr.txt
    RC=$?
    echo "$(date '+%Y-%m-%dT%H:%M:%S%z') end ${V} ${I} exit ${RC}" >> $LOG/run_all.log
    if [ $RC -ne 0 ]; then echo "FAULT_OR_REFUSAL ${V} ${I} exit ${RC}" >> $LOG/run_all.log; fi
    if [ -f $OUT/scores/${V}__${I}.tsv.gz ]; then shasum -a 256 $OUT/scores/${V}__${I}.tsv.gz >> $OUT/score_file_checksums.txt; fi
  done
done
echo "finished $(date '+%Y-%m-%dT%H:%M:%S%z')" >> $LOG/run_all.log
