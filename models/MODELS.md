# Systems and model files

No weight file is in this pack. Each must be obtained from its source at the pinned revision and checked against the SHA-256 below. `weights_manifest.txt` is the list as checked on the author's machine on 18 December 2026; every checksum there equalled the public listing on that day.

Licence statements are the author's assistant's reading of the sources on 18 December 2026 (`protocol/01_licences_and_terms.md`). They are not legal advice.

## The five systems, seven variants

| Code | System | Source and pinned revision | Width | Quantisation |
|---|---|---|---|---|
| BM25 | Okapi BM25, own code (`code/src/retrieval/bm25.py`), k1 = 1.5, b = 0.75, no stemming, no stop words | none | n/a | n/a |
| E5 | multilingual-e5-base | `intfloat/multilingual-e5-base`, revision `d128750597153bb5987e10b1c3493a34e5a4502a` | 768 | float32 |
| BGE | BGE-M3, dense vector only | `BAAI/bge-m3`, revision `5617a9f61b028005a4858fdac845db406aefb181` | 1,024 | float32 |
| GEN-Q8, GEN-BF16 | EmbeddingGemma 2, general, community GGUF conversion, text encoder | `ggml-org/embeddinggemma-2-GGUF`, revision `6ea3e3a309d12a4779cfda98b8c19800d2d5da71` | 768 | Q8_0 (primary), BF16 |
| BIO-Q8, BIO-BF16 | EmbeddingGemma for Biomedicine, community GGUF conversion, text encoder | `ggml-org/embeddinggemma-biomed-GGUF`, revision `40155151d59681797c8a9500ee9ec8bc0bb91c2e` | 768 | Q8_0 (primary), BF16 |

The official models behind the two conversions are `google/embeddinggemma-2` (revision `f9972ac22e696a105c482202646979e33e4b5a1e`, not gated) and `google/embeddinggemma-biomed` (revision `a25d1dc4e8aa30d1c18f0dec5562e8fdeb08ef56`, gated). The official weights were not used. Results may differ for them.

## Weight files

| Variant | File | Bytes | SHA-256 |
|---|---|---|---|
| GEN-Q8 | `embeddinggemma-2-Q8_0.gguf` | 309,855,456 | `2188ac1deca4b77dffefd603c2776a9d76d9d74ec01841392982ebb840b09135` |
| GEN-BF16 | `embeddinggemma-2-BF16.gguf` | 557,950,176 | `68bae29d62fb8c7d23e98d21fd4662753ddd636e6b62b8a70dfe059a9844f216` |
| BIO-Q8 | `embeddinggemma-biomed-Q8_0.gguf` | 309,855,840 | `44360bca3607b80cdac3e4f423f0ba8049eedd9d7181af5897af2880e29f6bbc` |
| BIO-BF16 | `embeddinggemma-biomed-BF16.gguf` | 557,950,560 | `dcb79e60fc6ecf35929e37db8a882c666d596725d76543d76d6dfbda133ede8c` |
| E5 | `model.safetensors` | 1,112,201,288 | `a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7` |
| BGE | `pytorch_model.bin` (this revision has no safetensors file) | 2,271,145,830 | `b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38` |

The configuration and tokeniser files of E5 and BGE, with sizes and checksums, are in `weights_manifest.txt`. The image and audio projector files of the Gemma repositories were not used.

## Licences

| System | Licence | Note |
|---|---|---|
| BM25 | own code | |
| multilingual-e5-base | MIT | |
| BGE-M3 | MIT | |
| EmbeddingGemma 2 | Apache 2.0, not gated | The model card says deployments must follow the Gemma Prohibited Use Policy |
| EmbeddingGemma for Biomedicine | Health AI Developer Foundations Terms of Use | The terms apply whatever the source of the copy. Distribution of the weights is conditional, so this pack names the model and does not include it. The public model card says outputs are not intended to directly inform clinical diagnosis, patient management or treatment. No clause against benchmarking or publishing evaluation results was found |

Nothing in this pack suggests that Google, or any other model developer, took part in or endorsed the study.

## Text given to each system

Queries are given exactly as written after Unicode NFC normalisation. No translation, no transliteration.

| System | Query | Document, title plus abstract index (TA) | Document, abstract-only index (A) |
|---|---|---|---|
| BM25 | the query, tokenised | title, a space, abstract | abstract |
| E5 | `query: ` + query | `passage: ` + title + `. ` + abstract | `passage: ` + abstract |
| BGE | the query, no prefix | title + `. ` + abstract | abstract |
| both Gemma files | `task: search result \| query: ` + query | `title: ` + title + ` \| text: ` + abstract | `title: none \| text: ` + abstract |

Dense vectors are L2-normalised and scored by dot product, exactly, over the whole corpus. Pooling: mean for E5 and for both Gemma files (as set in the files' own metadata), CLS for BGE.

## Token limits and what was cut

Counted with each model's own tokeniser, prefix and special tokens included. Inputs over the limit are cut at the right-hand end.

| System | Limit used | Documents over the limit, TA | Documents over the limit, A | Targets over the limit, TA | Longest document, TA (tokens) | Longest query (tokens) |
|---|---|---|---|---|---|---|
| E5 | 512 | 3,379 of 8,952 | 2,516 | 69 of 150 | 1,340 | 69 |
| BGE | 2,048 | 0 | 0 | 0 | 1,338 | 66 |
| both Gemma files | 2,048 | 0 | 0 | 0 | 1,613 | 74 |

No query was over any limit. E5 therefore saw only the first part of 38% of documents and of 46% of targets, and every result that involves it is read with that in mind.

## Runtime

- Gemma files: llama-cpp-python 0.3.38, processor only (no GPU layers), context 2,048, one text per call, ten threads.
- E5 and BGE: sentence-transformers 5.1.2 with torch 2.8.0, processor only, 32-bit floating point, one text per call, ten threads.
- One machine: Apple M5 Pro laptop, macOS 27.2.1, Python 3.9.6. Full versions: `code/requirements.lock` and each run log in `audit/run_of_record_logs/`.

## Embedding width

All 768 output values are used for both Gemma files, with no truncation of vector length. The library's ordinary embedding call returns only the first 512 values for these files, so the scoring code reads the full output itself (through `llama_get_embeddings_seq`, taking the model's declared output width) and a test checks the length. This observation was made on one machine with one library version and has not been confirmed by anyone else.

## What is known and not known about the two Gemma files

Read from the files' own headers on 18 December 2026: both declare architecture `gemma-embedding2`, 24 blocks, 413 tensors, output length 768, mean pooling. The biomedical file declares EmbeddingGemma 2 as its base model. Both conversions were published by the same community organisation; the general file's card says it was converted automatically.

Not known: the full training data and procedure of the biomedical model, its training cutoff, and whether the two conversions used the same converter version. So a difference between the files is a difference between these two files. It is not shown that biomedical training is the only difference.

## Not study systems

`intfloat/multilingual-e5-small` (revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, MIT) was used only as a gauge on the calibration questions. The questions were drafted with Anthropic `claude-sonnet-5-5` through its API; it is not a system under test.
