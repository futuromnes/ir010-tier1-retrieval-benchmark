# Independent check of the outside timestamp

20 December 2026. Carried out by the AI assistant. No Bitcoin node was used.

## What was checked

`ots info FREEZE_MANIFEST.json.ots` recomputes, on this machine and from the manifest's SHA-256 alone (`abc865333f1912a31bceb3f5982c5a5b41c197f57841cffbda43a0f8ce536c36`), the Merkle root that each attested Bitcoin block must carry. Those three roots were compared with the block headers published by two unrelated public block explorers. Only block heights were sent to the explorers.

| Block | Merkle root computed from the receipt | blockstream.info | blockchain.info | Block header time (UTC) | In IST |
|---|---|---|---|---|---|
| 980842 | e0e3d7192fa82875e2552ffcee13ed34718969acb3da6cd3f56b9440c9642d58 | same | same | 2026-12-19 20:34:08 | 20 Dec 02:04:08 |
| 980846 | 9456bd67f247537bb94e0370b6a876dd49be0b20b972d55e3a44c53b03edd227 | same | same | 2026-12-19 21:55:25 | 20 Dec 03:25:25 |
| 980847 | f940643404e5bc63a6317440404b4dcb896897cd7043f6e5f6a7fa4d27bbe61b | same | same | 2026-12-19 22:00:56 | 20 Dec 03:30:56 |

Block hashes: 980842 `000000000000000000006baafb6b980d178412acad0089e3fdcb0668bbde6d63`; 980846 `000000000000000000011ae2eb70a60d1bd37afdd11f677f54bd8dc2513cc16d`; 980847 `000000000000000000017dd23422436a3be526b8af8fb9e7cf0180767a0ca83a`. Both explorers gave the same hash, root and time for each block. A third explorer (mempool.space) did not answer.

## What this shows

The manifest with that checksum existed no later than the mining of block 980842.

## What it does not show, stated plainly

1. The earliest block's header time is 02:04:08 IST. The run log gives the start of the first system (the keyword system) as 02:03:44 IST and its end as 02:03:58 IST. So the earliest block is about 24 seconds later than the start of the run. Block header times are set by miners and can be off by many minutes. The block anchor therefore shows that the manifest existed at about the moment the run began and about seven hours before it ended (08:58 IST). It does not, alone, prove that the manifest existed before the first score was written.
2. The order "freeze, then run" rests otherwise on local records: the manifest commit (01:47:30 IST), the receipt commit (01:47:51 IST), the calendar servers' acceptance at about 01:47 IST, and the run log. Local records can be checked by a reader but were written on the author's machine.
3. A timestamp proves that a file existed. It cannot prove that no system was run on the questions before the freeze. That rests on the run guard, the logs and the author's statement.
4. This is a check against public explorers, not against a Bitcoin node. Anyone can repeat it, or run `ots verify` against their own node.
