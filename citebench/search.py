"""Two independent retrievers over auditable source passages."""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]*")
MODES = ("bm25", "chargram", "hybrid")


def words(text: str) -> list[str]:
    return TOKEN.findall(text.casefold())


def grams(text: str) -> list[str]:
    # Use boundaries so subsequences have useful spelling signal.
    return [p[i:i + 3] for term in words(text)
            for p in ("^" + term + "$",) for i in range(len(p) - 2)]


@dataclass(frozen=True, slots=True)
class Passage:
    id: str
    title: str
    text: str
    source: str
    line_start: int
    line_end: int


@dataclass(frozen=True, slots=True)
class Hit:
    passage: Passage
    score: float


def load_corpus(root: Path) -> list[Passage]:
    """Each nonblank block in a UTF-8 Markdown file is one passage."""
    passages: list[Passage] = []
    for file in sorted(root.glob("*.md")):
        if not SLUG.fullmatch(file.stem):
            raise ValueError(f"invalid source slug: {file.name}")
        lines = file.read_text(encoding="utf-8").splitlines()
        if not lines or not lines[0].startswith("# ") or not lines[0][2:].strip():
            raise ValueError(f"{file.name}: expected a top-level title")
        block: list[str] = []
        start = 0
        count = 0
        for lineno, line in enumerate(lines[1:] + [""], start=2):
            if line.strip():
                if not block:
                    start = lineno
                block.append(line)
            elif block:
                count += 1
                passages.append(Passage(f"{file.stem}:{count}", lines[0][2:].strip(),
                                        "\n".join(block), file.name, start, lineno - 1))
                block.clear()
        if not count:
            raise ValueError(f"{file.name}: no passages")
    if not passages:
        raise ValueError(f"{root}: no Markdown documents")
    return passages


class Index:
    def __init__(self, passages: Iterable[Passage]):
        self.passages = {p.id: p for p in passages}
        if not self.passages:
            raise ValueError("empty corpus")
        self._word: dict[str, dict[str, int]] = defaultdict(dict)
        self._char: dict[str, dict[str, float]] = defaultdict(dict)
        self._counts: dict[str, int] = {}
        trigram_vectors = {}
        for pid, p in self.passages.items():
            terms = Counter(words(p.title + " " + p.text))
            self._counts[pid] = terms.total()
            for term, n in terms.items():
                self._word[term][pid] = n
            trigram_vectors[pid] = Counter(grams(p.title + " " + p.text))
        self._avglen = sum(self._counts.values()) / len(self.passages) or 1.0
        df = Counter(k for v in trigram_vectors.values() for k in v)
        self._idf = {k: 1 + math.log((1 + len(self.passages)) / (1 + n))
                     for k, n in df.items()}
        for pid, vector in trigram_vectors.items():
            weights = self._normalize(vector)
            for term, v in weights.items():
                self._char[term][pid] = v

    def _normalize(self, counts: Counter) -> dict[str, float]:
        weights = {k: (1 + math.log(n)) * self._idf[k]
                   for k, n in counts.items() if k in self._idf}
        norm = math.sqrt(sum(x * x for x in weights.values()))
        return {k: v / norm for k, v in weights.items()} if norm else {}

    def _bm25(self, query: str) -> dict[str, float]:
        score: dict[str, float] = defaultdict(float)
        n, k1, b = len(self.passages), 1.2, 0.75
        for term in sorted(set(words(query))):
            posting = self._word.get(term, {})
            idf = math.log1p((n - len(posting) + 0.5) / (len(posting) + 0.5))
            for pid, tf in posting.items():
                length = self._counts[pid] / self._avglen
                score[pid] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length))
        return score

    def _chargram(self, query: str) -> dict[str, float]:
        score: dict[str, float] = defaultdict(float)
        for term, q in self._normalize(Counter(grams(query))).items():
            for pid, d in self._char[term].items():
                score[pid] += q * d
        return score

    @staticmethod
    def _order(scores: dict[str, float]) -> list[str]:
        # Stable ties, even when equivalent sums differ at floating-point scale.
        return sorted(scores, key=lambda key: (-round(scores[key], 12), key))

    def search(self, query: str, mode: str = "hybrid", k: int = 5) -> list[Hit]:
        if mode not in MODES or k < 1:
            raise ValueError("unknown mode or k < 1")
        if mode == "bm25":
            scores = self._bm25(query)
        elif mode == "chargram":
            scores = self._chargram(query)
        else:
            scores = defaultdict(float)
            for r in (self._bm25(query), self._chargram(query)):
                # Fuse order rather than add incomparable raw scores.
                for rank, pid in enumerate(self._order(r)[:30], start=1):
                    scores[pid] += 1 / (20 + rank)
        return [Hit(self.passages[pid], scores[pid]) for pid in self._order(scores)[:k]]


@dataclass(frozen=True, slots=True)
class Judgement:
    id: str
    split: str
    query: str
    grades: dict[str, int]


def load_judgements(file: Path, known_ids: set[str]) -> list[Judgement]:
    rows: list[Judgement] = []
    seen = set()
    for raw in json.loads(file.read_text(encoding="utf-8")):
        row = Judgement(**raw)
        if (not row.id or row.id in seen or row.split not in {"dev", "test"}
                or not row.query.strip() or not row.grades
                or not set(row.grades).issubset(known_ids)
                or any(type(x) is not int or not 1 <= x <= 3 for x in row.grades.values())):
            raise ValueError(f"invalid benchmark row: {row.id}")
        seen.add(row.id)
        rows.append(row)
    return rows


def metrics(ids: list[str], grades: dict[str, int], k: int) -> dict[str, float]:
    """Macro-aggregatable per-query metrics. Unjudged passages are treated as irrelevant."""
    if k < 1:
        raise ValueError("k < 1")
    unique = list(dict.fromkeys(ids))[:k]
    binary = {pid for pid, grade in grades.items() if grade > 0}
    found = [r for r, pid in enumerate(unique, 1) if pid in binary]
    dcg = sum((2 ** grades.get(pid, 0) - 1) / math.log2(r + 1)
              for r, pid in enumerate(unique, 1))
    ideal = sum((2 ** grade - 1) / math.log2(r + 1)
                for r, grade in enumerate(sorted(grades.values(), reverse=True)[:k], 1))
    return {
        "mrr": 1 / found[0] if found else 0.0,
        "recall": len(found) / len(binary) if binary else 0.0,
        "ndcg": dcg / ideal if ideal else 0.0,
    }


def benchmark(index: Index, rows: list[Judgement], modes: Iterable[str], k: int) -> dict:
    if not rows:
        raise ValueError("no benchmark queries in this split")
    result = {}
    for mode in modes:
        per_query = []
        for row in rows:
            ids = [hit.passage.id for hit in index.search(row.query, mode, k)]
            per_query.append({"id": row.id, "query": row.query, "retrieved": ids,
                              "relevance": row.grades, **metrics(ids, row.grades, k)})
        result[mode] = {
            "average": {key: sum(row[key] for row in per_query) / len(per_query)
                        for key in ("mrr", "recall", "ndcg")},
            "queries": per_query,
        }
    return result
