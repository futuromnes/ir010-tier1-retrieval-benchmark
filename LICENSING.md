# Rights and licences

20 December 2026. Prepared by the AI assistant. The licences and safeguards below were approved by the author on 20 December 2026. These are a careful reader's findings from the terms recorded in `protocol/01_licences_and_terms.md`. They are not legal advice, and no lawyer has read them.

## Summary

| Material | Licence or position | Status |
|---|---|---|
| Code (`code/`, `portable/`, `rankings/make_top20.py`, figure and build programs) | Apache License 2.0 | Approved 20 December 2026 |
| Manuscript and supplement | CC BY 4.0. The Information Retrieval Research Journal publishes under CC BY and authors keep copyright | Approved 20 December 2026 |
| Questions, question records, audit records, scores, rankings, analysis outputs, protocol and reports | CC BY 4.0, for the materials over which the author holds the necessary rights | Approved 20 December 2026 |
| Corpus identifiers and bibliographic metadata | From OpenAlex, CC0. Passed on as it is, without a separate permission step | Decided 20 December 2026 |
| Abstract texts | Not released | Decided on 18 December 2026 |
| Model weights | Not released | Decided on 18 December 2026 |
| The raw replies of the three AI critics | Not released. The consolidated record is released. See section 6 | Decided 20 December 2026 |
| `source_fact` and `answer` text for targets without a confirmed CC BY licence | Withheld in every public file. See section 3 | Decided 20 December 2026 |

## 1. Code: Apache 2.0

All code was written for this study by an AI assistant under the founder's direction. Two frozen files say they were adapted from the founder's own earlier private programs. No third-party source code is copied into the pack. The programs import third-party packages (numpy, scipy, sentence-transformers, torch, llama-cpp-python and others in `code/requirements.lock`) and do not include them; their licences, as declared in package metadata, are MIT, BSD or Apache 2.0. Apache 2.0 is compatible with all of these and gives users a patent grant. Text: `LICENSE-CODE-Apache-2.0.txt`.

One point outside our reach: whether text written by an AI system can carry copyright differs between countries and is unsettled. The licences state what the founder permits in so far as he holds rights. Where no right exists, nothing restricts reuse anyway.

## 2. Manuscript and data: CC BY 4.0

CC BY 4.0 lets anyone reuse the material for any purpose with credit. It matches the stated aim that others can reproduce, challenge and extend the work, and it is what the first-choice journal uses. Scope and notices: `LICENSE-DATA-CC-BY-4.0.md`.

## 3. The questions and the abstracts they were written from

No abstract text is in the release. What is derived from the abstracts:

- The questions. Each is the study's own wording about a published finding. A mechanical check, applied to every English, Romanised Hindi and Hinglish version, forbids a copied run of four or more consecutive words from the title or abstract, and all 150 pass. Findings and facts are not protected by copyright; the wording is ours.
- Two short fields in the frozen question file, `source_fact` and `answer`, written by the drafting model: a one-sentence statement of the finding and of the answer (about 30 and 20 words on average). They were not subject to the copying check. Measured for this review: the longest run of consecutive words shared with the abstract has a median of 3 words; the longest anywhere is 17 words (question F074, whose source is confirmed CC BY), and among the 29 targets whose CC BY licence is not confirmed the longest is 7 words (F022), with 7 of the 29 at 5 words or more.
- Titles and journal names. These are bibliographic facts, present in OpenAlex's CC0 metadata.

Licence status of the 150 target abstracts at Crossref (18 December 2026): CC BY confirmed for 121; no licence recorded for 23; a non-Creative-Commons address only for 4 (two are text-mining policy addresses, which say nothing either way); one lookup failed (F062); and one conflict, F138, which Crossref records as CC BY-NC 4.0 while OpenAlex records CC BY.

What was decided and applied (author's decision of 20 December 2026: "Take the cautious approach to source_fact and answer fields where source licensing is unclear. Apply consistent redaction across public files, including drafts, calibration records and audit logs. Preserve the original frozen files privately with their checksums."):

1. The questions for all 150 targets are released in all four versions, including F138. A question about a published fact, in our own words and with a citation, is not a copy of the abstract. This is the assistant's reading.
2. The `source_fact` and `answer` text is withheld for every target whose abstract is not confirmed as CC BY at Crossref: 29 of the 150 final targets, 5 of the 15 reserve targets and 29 of the 30 calibration targets (calibration targets were not audited one by one, so all but those confirmed in the corpus sample audit are treated as unconfirmed). The text is replaced by `[withheld: source licence not confirmed]` in every public file where it occurs: the frozen question file, the questions as drafted, the redrafts, the reserve and calibration records, the edit log and the exploratory X4 listing. The same rule is applied in the Zenodo pack, the GitHub bundle and the Hugging Face bundle.
3. Because of this, the release copies of four manifest files (`questions/frozen_candidate.jsonl`, `questions/edit_log.jsonl`, `questions/final_questions.jsonl`, `questions/reserve_questions.jsonl`) do not match their manifest checksums. `audit/REDACTION_LOG.md` gives the checksum of each original. The unaltered frozen files are kept privately by the author and can be shown to an editor or auditor. The statistical analysis does not read these fields; it was rerun from the pack after the change and gave byte-identical results (`REPRODUCTION_TEST.md`).
4. Attribution: every question file carries the target's OpenAlex number, DOI, title and journal.

## 4. OpenAlex

OpenAlex states that its data is CC0. Its Terms of Service, last revised 2 October 2026, contain a sentence that forbids "unauthorized use, reproduction, modification, distribution or republication of the Data or Database" without written consent. OpenAlex's own help page says the Terms govern the service and not reuse of the CC0 data, and this release relies on that. The author decided on 20 December 2026 to release ordinary OpenAlex CC0 bibliographic metadata without making a separate permission an additional step. The release carries identifiers, DOIs, titles, journals, years and our own type and area labels for 8,952 works, and per-document checksums. No abstract text is released.

## 5. The drafting provider's terms

Recorded in `protocol/01_licences_and_terms.md`, section 6, as read on 18 December 2026:

- Anthropic Commercial Terms of Service, effective date shown 17 June 2025, section B: "Anthropic agrees that Customer (a) retains all rights to its Inputs, and (b) owns its Outputs." Section D.4 forbids using the services "to build a competing product or service, including to train competing AI models". Nothing in the terms mentions benchmarks or bars publishing outputs.
- Anthropic Usage Policy, effective 8 December 2026: outputs may not be used "to train an AI model ... without prior authorization". The policy does not say whether an evaluation set counts.

Finding: the drafted questions belong to the customer and may be published. Because a CC BY licence cannot carry a "no training" condition, the release says in plain words, beside the licence, that the set is offered for evaluation and that anyone who wants to train on it should read the provider's current terms. That notice is information, not a licence condition. The same terms cover the protocol, code and reports written with the AI assistant.

## 6. The three AI critiques: consolidated record released, raw replies withheld

The protocol (section 16) said the three critiques and the decisions on them would be published. The raw replies of the three AI systems (ChatGPT, Grok, Muse), as the author received them in his own chat sessions, are not in this release. The terms of those three providers on ownership and republishing of chat outputs were not read during this study and are not recorded in `protocol/01_licences_and_terms.md`, and this note does not guess at them. The author decided on 20 December 2026 to publish the consolidated record and keep the raw conversations private.

What is released: `protocol/05_round1_review_consolidated.md`, written for this study, which lists every finding of the three critiques and the decision on it; the change log; the packets that were sent; and the operator log with each reply's checksum and model label. What is withheld: the four reply files, which are in the freeze manifest under `assignments/round1_protocol_critique/replies/`. Their checksums are in the manifest. They are kept privately and can be shown to an editor or auditor. This is an exception to what the protocol promised, and it is stated in the README, the datasheet and the manuscript's data statement.

## 7. The biomedical model's terms

Recorded in `protocol/01_licences_and_terms.md`, section 3.5: the Health AI Developer Foundations Terms of Use (last modified 15 November 2024) and Prohibited Use Policy (14 November 2024) were read in full. No clause on benchmarks, evaluations, comparisons or the publication of results was found. Section 3.3: "Google will not claim ownership over any original Outputs you generate using HAI-DEF". Distribution of weights is conditional, so no weights are released. The terms forbid suggesting endorsement and making misleading claims of capability in health; the release states that nothing here is clinically validated and that no developer took part. The founder's own record says a lawyer's read is required before any product use; for publishing benchmark scores the founder may judge that unnecessary. FLAGGED FOR THE FOUNDER as his decision, unchanged from 18 December.

The general Gemma file is Apache 2.0. multilingual-e5-base and BGE-M3 are MIT. No clause restricting benchmarks was found for any of them.

## 8. Other third-party material in the pack

- No saved copies of third-party web pages, model cards or terms are included; their addresses and dates read are cited.
- Short quotations from terms and policies appear in `protocol/01_licences_and_terms.md`, each attributed, for the purpose of recording what was relied on.
- The Apache 2.0 licence text is reproduced as its own terms allow.
- Logs of package installation and model download contain file names and public addresses only.
- The opening words of 52 abstracts were removed from one exploratory listing (`audit/REDACTION_LOG.md`).

## 9. Decisions made, and what stays open

Decided by the author on 20 December 2026:

1. Apache 2.0 for code; CC BY 4.0 for the manuscript and for the research materials over which the author holds the necessary rights.
2. No abstract texts and no model weights are redistributed.
3. `source_fact` and `answer` text withheld where the source licence is not confirmed, consistently across public files; originals kept privately with their checksums (section 3).
4. Consolidated AI critique record published; raw conversations kept private; the exception disclosed (section 6).
5. Ordinary OpenAlex CC0 bibliographic metadata released without a separate permission step (section 4).

Still open, unchanged from 18 December 2026: whether a lawyer reads the biomedical model's terms before publication (section 7). The author has not stated a decision on this point. The assistant's reading is that publishing benchmark scores is not restricted by those terms; that reading is not a legal opinion.
