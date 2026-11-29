# Content-span retrieval benchmark (30 pilot questions)

This directory adds the 30-question benchmark without replacing the existing root benchmark.

Retrieval dependency: Legally-Illigal/tillegal-ai, branch feature/retrieval-bm25-dense-hybrid,
commit 641cbbc5c89c28513f3359de00a33662e58a11a1. The provenance.json file records the original
pilot import; it is historical, not the current retrieval revision.

The pinned retrieval source is bundled in `project-reranking/` at commit
`641cbbc5c89c28513f3359de00a33662e58a11a1`. Clone this benchmark branch
and use the bundled code; no second Git checkout is required.

Use a Python environment with that project's dependencies. Edit the local Python and model paths
in run_benchmark.ps1 for your machine. Models, credentials and database snapshots are not bundled. With `huggingface_hub` installed, `run_benchmark.ps1` downloads the two pinned public checkpoints on first use; set `BENCHMARK_E5_MODEL_PATH` and `BENCHMARK_RERANK_MODEL_PATH` to use existing copies.
The script prompts for the Supabase service role key without displaying it.

```powershell
.\run_benchmark.ps1
```

Modes: BM25, Dense, Hybrid, Hybrid + cross-encoder reranker. top_k=20; metrics @5/@10/@20.
The dataset contains 30 questions and 41 reviewed evidence groups. Matching uses canonical source
spans and verified source bindings. Unknown alignment is scoped to the bound source document;
chunks from other source records do not support this source-specific gold.

Official means the benchmark's validation gates passed for pilot_dev; it is not an independent
test or verification of current legal validity. Existing notes describe earlier scorer iterations;
new run reports are authoritative for measured results. No historical report is bundled as a new run.

Offline tests requiring a historical snapshot skip when that optional snapshot is absent.
Run offline tests with the prepared environment:

```powershell
python -m pytest -q test_content.py test_compare_reranking.py
python content_bench.py check
```
