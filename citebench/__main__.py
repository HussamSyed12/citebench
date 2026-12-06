"""Run the search CLI, benchmark, or local dashboard."""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .search import MODES, Index, benchmark, load_corpus, load_judgements

DATA = Path(__file__).parent / "data"


def positive(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 100:
        raise argparse.ArgumentTypeError("expected 1–100")
    return number


def port(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("expected 1–65535")
    return number


def main() -> None:
    parser = argparse.ArgumentParser(prog="citebench", description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DATA / "corpus")
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="rank passages for a query")
    search.add_argument("query")
    search.add_argument("--mode", choices=MODES, default="hybrid")
    search.add_argument("-k", type=positive, default=5)
    search.add_argument("--json", action="store_true")
    evaluate = commands.add_parser("evaluate", help="score a labeled benchmark")
    evaluate.add_argument("--labels", type=Path, default=DATA / "judgements.json")
    evaluate.add_argument("--split", choices=("dev", "test"), default="test")
    evaluate.add_argument("--mode", choices=(*MODES, "all"), default="all")
    evaluate.add_argument("-k", type=positive, default=5)
    evaluate.add_argument("--json", action="store_true")
    web = commands.add_parser("serve", help="start the loopback dashboard")
    web.add_argument("--port", type=port, default=8787)
    web.add_argument("--labels", type=Path, default=DATA / "judgements.json")
    args = parser.parse_args()
    try:
        index = Index(load_corpus(args.corpus))
        if args.command == "search":
            hits = index.search(args.query, args.mode, args.k)
            if args.json:
                print(json.dumps([asdict(h) for h in hits], ensure_ascii=False, indent=2))
            elif not hits:
                print("No matching passages.")
            else:
                for i, hit in enumerate(hits, 1):
                    p = hit.passage
                    print(f"{i:2}. {p.title}  [{p.id} | {hit.score:.4f}]")
                    print(f"    Source: {p.source}:{p.line_start}–{p.line_end}")
                    print("    " + p.text.replace("\n", "\n    ") + "\n")
        elif args.command == "evaluate":
            labels = load_judgements(args.labels, set(index.passages))
            rows = [row for row in labels if row.split == args.split]
            modes = MODES if args.mode == "all" else (args.mode,)
            result = benchmark(index, rows, modes, args.k)
            if args.json:
                print(json.dumps({"split": args.split, "k": args.k, "modes": result},
                                 ensure_ascii=False, indent=2))
            else:
                print(f"{args.split} split · {len(rows)} queries · k={args.k}")
                print(f"{'Method':<12} {'MRR':>8} {'Recall':>8} {'nDCG':>8}")
                for mode, report in result.items():
                    a = report["average"]
                    print(f"{mode:<12} {a['mrr']:8.3f} {a['recall']:8.3f} {a['ndcg']:8.3f}")
        else:
            from .web import serve
            labels = load_judgements(args.labels, set(index.passages))
            serve(index, labels, args.port)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"citebench: {error}\n")


if __name__ == "__main__":
    main()
