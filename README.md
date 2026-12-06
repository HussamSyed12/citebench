# CiteBench

> AI-assisted portfolio prototype; uses synthetic examples only.

An evidence search engine and ranking evaluation lab. Take a query like **“plaiyer day-sevn retenton after first open”**, rank the relevant text, and trace every result to an exact line range in the source document. Compare the ranked output against labeled queries rather than relying on whether a demo answer sounds plausible.

Built with the Python standard library. No API keys, model downloads, private documents, or services required.

## Try it

From the repository root with Python **3.11+**:

```bash
python -m citebench search "plaiyer day-sevn retenton after first open" --mode hybrid -k 3
python -m citebench evaluate --split test -k 5
python -m citebench serve
```

Open [http://127.0.0.1:8787](http://127.0.0.1:8787) to try all three rankers, follow source references back to the corpus, and compare dev and test metrics. Both the CLI and the web UI call the same index. Add `--json` to a search or evaluation command for machine-readable scores, IDs, and source ranges.

To index your own Markdown files, use `python -m citebench --corpus ./notes search "query"`. Each UTF-8 file must begin with `# Title`; blank lines separate passages and filenames use lowercase ASCII letters, digits, underscores or hyphens. For a custom benchmark or dashboard also pass `--labels ./labels.json` after the subcommand.

## Architecture

```mermaid
flowchart LR
    A[Markdown documents] --> B[Paragraphs with source lines]
    B --> C[Word inverted index]
    B --> D[TF-IDF trigram index]
    Q[Query] --> C
    Q --> D
    C --> E[BM25 ranking]
    D --> F[Cosine ranking]
    E --> G[Reciprocal rank fusion]
    F --> G
    E --> H[Ranked evidence and line ranges]
    F --> H
    G --> H
    H --> I[MRR, Recall and nDCG]
    J[Graded relevance labels] --> I
```

- **BM25:** word-level inverted postings with document frequency saturation and passage-length normalization. Good for exact technical terms; does not resolve typos or synonyms by itself.
- **Character trigrams:** sparse log-TF × IDF vectors scored with cosine similarity. Character overlaps recover spelling variation, but also bring near-matches that can be wrong.
- **Hybrid:** reciprocal rank fusion over the first 30 candidates per ranker, with contribution `1 / (20 + rank)`. It combines orders rather than mixing incompatible raw score scales. The final score is not a confidence estimate.
- **Provenance:** results include a stable ID in the current corpus revision and inclusive one-based line ranges. Inserting a paragraph can change IDs and requires revalidating judgments; this prototype does not promise cross-revision citation stability.

## Measured result

The ten original synthetic engineering runbooks yield 22 passages. The 20 labeled queries are split into 8 development and 12 test queries over the **same corpus**, with non-overlapping query IDs; the test split is not an unseen-document or independent benchmark. Relevance is graded 1–3, unjudged passages are treated as irrelevant, and every metric is macro-averaged. MRR@5 rewards the first relevant hit, Recall@5 checks coverage of judged hits, and nDCG@5 also rewards ranking highly relevant passages first.

**12 test queries, k=5**, measured locally with the checked-in dataset:

| Retriever | MRR | Recall | nDCG |
| --- | ---: | ---: | ---: |
| BM25 | 0.917 | 0.875 | 0.871 |
| Character trigrams | 0.938 | 0.917 | 0.881 |
| Hybrid | 1.000 | 0.917 | 0.921 |

See the [actual per-query output](examples/test-k5.json), and regenerate with `python -m citebench evaluate --split test -k 5 --json`. A perfect hybrid MRR does **not** mean perfect retrieval: for the duplicate-webhook test, it finds related retry guidance first but misses the most helpful unique-constraint passage in the top five. The synthetic docs and labels were authored together, so this small run is a regression/demo benchmark, not evidence of production search quality.

## Tests and limits

```bash
python -m unittest discover -s tests -v
```

Tests cover citations, Markdown block handling, typo recovery, stable ties, graded metrics, label integrity, CLI output, and a real HTTP search request. GitHub Actions runs the suite on Python 3.11–3.13 on pushes and pull requests.

The index is rebuilt in memory, results use paragraph and title context only, the dashboard is loopback-only, and there is no generated-answer layer. For a larger corpus, the next steps would be an immutable/versioned index and an independently judged benchmark. Measure cold build time, query p95, and index footprint before choosing a persistent backend. For paraphrase failures, compare a controlled synonym expansion or an embedding baseline on independently judged queries rather than judging by a single anecdote.
