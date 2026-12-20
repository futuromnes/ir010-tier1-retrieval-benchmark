# Freeze record, IR-010 Tier 1

Manifest file: FREEZE_MANIFEST.json

Manifest SHA-256: abc865333f1912a31bceb3f5982c5a5b41c197f57841cffbda43a0f8ce536c36

Git commit of the manifest: 50ebf4d4848feca445b87932405ff124ace60548

Outside timestamp receipt: FREEZE_MANIFEST.json.ots, made on 20 December 2026 at about 01:47 IST with OpenTimestamps. Only the manifest's SHA-256 was sent, to four public calendar servers. Receipt SHA-256: af264f0d3f20ac7db1df06f48f850cc1ee33afa6d55b176394d59d3326b3cb1c. The receipt is pending: the calendars anchor it in the Bitcoin block chain within some hours, after which `.venv/bin/ots upgrade FREEZE_MANIFEST.json.ots` completes it.

Publication decision, made by the founder on 18 December 2026 before any system was run: "We commit to publishing the research regardless of whether the results are positive, negative or inconclusive, subject to licensing and research integrity requirements."

Restated by the founder on 20 December 2026, with his instruction to prepare the freeze: "We remain committed to publishing the findings regardless of whether the results are positive, negative or inconclusive."

Questions kept: 150 (10 in each of 15 clinical areas; 600 queries across four language conditions). Excluded: 0. Edited: 64. Record of the review: review/review_record_2026-12-20.md

The author is a native Hindi speaker (his statement of 20 December 2026, recorded here because the review record is inside the manifest).

Founder's approval: GIVEN in writing on 20 December 2026, in the working session, after he read the pre-execution report. His message is copied word for word on the next line (its paragraphs joined into one line, nothing added or removed), and again below with its paragraph breaks.

FOUNDER APPROVAL: I have reviewed the pre-execution report and formally approve the freeze and execution of IR-010 Tier 1. I approve the manifest with SHA-256 checksum: abc865333f1912a31bceb3f5982c5a5b41c197f57841cffbda43a0f8ce536c36 Verify all checksums and execution safeguards against the frozen manifest before starting. For transparency, ChatGPT assisted with identifying the scientific wording issues and suggesting the revised English wording for F001. Claude assisted with its Hindi versions. Record this accurately in the audit trail. Execute the benchmark according to the frozen protocol. Do not change the questions, models, statistical methodology or evaluation criteria. Preserve every result, including unexpected or negative findings, and follow the prescribed fault-handling procedures. Track the external timestamp until anchoring is confirmed. Once execution and both statistical analyses are complete, prepare the full results, tables, limitations, reproducibility report and manuscript outline. Our commitment to open publication remains unchanged regardless of the outcome.

The same message with its paragraph breaks:

> I have reviewed the pre-execution report and formally approve the freeze and execution of IR-010 Tier 1.

> I approve the manifest with SHA-256 checksum:

> abc865333f1912a31bceb3f5982c5a5b41c197f57841cffbda43a0f8ce536c36

> Verify all checksums and execution safeguards against the frozen manifest before starting.

> For transparency, ChatGPT assisted with identifying the scientific wording issues and suggesting the revised English wording for F001. Claude assisted with its Hindi versions. Record this accurately in the audit trail.

> Execute the benchmark according to the frozen protocol. Do not change the questions, models, statistical methodology or evaluation criteria.

> Preserve every result, including unexpected or negative findings, and follow the prescribed fault-handling procedures.

> Track the external timestamp until anchoring is confirmed.

> Once execution and both statistical analyses are complete, prepare the full results, tables, limitations, reproducibility report and manuscript outline.

> Our commitment to open publication remains unchanged regardless of the outcome.

## AI involvement in the questions

All 150 questions were initially drafted using Claude and subsequently reviewed by the author. The author edited 64 questions. For F001, ChatGPT assisted with English wording and Claude assisted with the Hindi, Romanised Hindi and Hinglish versions. The author reviewed and approved all final versions. The remaining 63 questions were edited independently by the author.

## After the run (added 20 December 2026)

Outside timestamp, anchored. On 20 December 2026 at about 09:19 IST `.venv/bin/ots upgrade FREEZE_MANIFEST.json.ots` completed the receipt. Three calendar servers returned Bitcoin block attestations: blocks 980842, 980846 and 980847. Receipt SHA-256 after the upgrade: e1dc3b64d26208ff71344a5cd820a528a6faa9359db420eb3bc132f5c1622501. The receipt as first issued is kept as FREEZE_MANIFEST.json.ots.bak. The attestations have not been checked against a Bitcoin node; none is installed on this machine.

Run of record. 02:03:44 to 08:58:17 IST on 20 December 2026. Fourteen runs, each once, all clean. `python src/freeze.py verify` after the run: all 69 files and 6 weight files match. No fault under specification section 9, no rerun, no void output. One event: the laptop slept from about 06:00 to 07:33 IST during GEN-BF16 on the abstract-only index; the process was suspended and resumed. Ruled not a fault before any result was read; the founder was told at 07:34 and agreed that the mechanical checks decide. Full list of deviations: docs/10_results_report.md section 8.

Analysis. Both statistical programs were run on the same score files: 0 disagreements. Results: docs/10_results_report.md and docs/11_results_tables.md. Nothing is published before the founder's review.

Note on this copy: on 20 December 2026, after publication, the statements about AI involvement in the questions were replaced by the author's own summary. The facts recorded are the same as in the archived version 1.0 on Zenodo.
