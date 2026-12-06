"""A deliberately local, read-only dashboard with no client-side dependencies."""
from __future__ import annotations

from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from .search import MODES, Index, Judgement, benchmark

CSS = """
:root{color-scheme:dark;--bg:#101923;--panel:#182535;--line:#354d63;--muted:#b2c6d9;--hi:#86e4c1}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#f2f7fa;font:1rem/1.6 system-ui,sans-serif}
main{width:min(960px,calc(100% - 2rem));margin:2rem auto 5rem}h1,h2,h3,p{margin:.25rem 0 .65rem}
h1{font-size:clamp(2.7rem,8vw,5.5rem);font-weight:780;line-height:1;letter-spacing:-.065em}
h2{font-size:1.4rem}.tag{font:700 .8rem ui-monospace,monospace;text-transform:uppercase;letter-spacing:.17em;color:var(--hi)}
p,small,caption{color:var(--muted)}a{color:var(--hi)}header{margin:2rem 0}form,article,.evaluation{background:var(--panel);border:1px solid var(--line);padding:1.15rem;border-radius:.8rem;margin:1rem 0}
.inputs{display:grid;grid-template-columns:1fr auto auto;gap:.75rem;align-items:end}
label{display:flex;flex-direction:column;gap:.3rem;font-weight:650}input,select,button{font:inherit;border:1px solid var(--line);border-radius:.4rem;padding:.55rem .7rem;color:inherit;background:var(--bg);width:100%;min-height:44px}
button{cursor:pointer;background:var(--hi);color:#132922;font-weight:750;border-color:var(--hi)}:focus-visible{outline:3px solid #f6df79;outline-offset:3px}
ul.examples{display:flex;flex-wrap:wrap;gap:.45rem .9rem;list-style:none;padding:0}span.rank{color:var(--hi);font:700 .9rem ui-monospace,monospace}blockquote{margin:.7rem 0;white-space:pre-wrap}.chosen{border:2px solid var(--hi)}
table{width:100%;border-collapse:collapse;text-align:left}caption{text-align:left;margin-bottom:.4rem}th,td{padding:.45rem 0;border-bottom:1px solid var(--line)}nav{margin:.3rem 0}
@media(max-width:650px){.inputs{grid-template-columns:1fr 1fr}.inputs label:first-child{grid-column:span 2}}
"""

LABELS = {"bm25": "BM25 · words", "chargram": "Trigrams · spelling", "hybrid": "Hybrid · rank fusion"}
EXAMPLES = ("validate an HMAC signature and replay window", "day-sevn retenton after first open",
            "rollback when a region gets slower")


def render(index: Index, query: str, mode: str, reports: dict[str, dict],
           split: str, counts: dict[str, int]) -> str:
    items = []
    if query:
        for i, hit in enumerate(index.search(query, mode), 1):
            p = hit.passage
            items.append(f'<article><span class="rank">RANK {i:02d} · '
                         f'{escape(p.id)}</span><h3>{escape(p.title)}</h3>'
                         f'<blockquote>{escape(p.text)}</blockquote>'
                         f'<small>Source: <a href="/source?{escape(urlencode({"id": p.id, "q": query, "mode": mode, "split": split}))}#hit"><code>'
                         f'{escape(p.source)}:{p.line_start}–{p.line_end}</code></a>'
                         f' · ranking score {hit.score:.4f}</small></article>')
    options = "".join(f'<option value="{m}"{" selected" if mode == m else ""}>'
                      f'{escape(LABELS[m])}</option>' for m in MODES)
    examples = "".join(f'<li><a href="/?{escape(urlencode({"q": q, "mode": mode, "split": split}))}">'
                       f'{escape(q)}</a></li>' for q in EXAMPLES)
    evaluation = "".join(f'<tr><th scope="row">{escape(LABELS[m])}</th>' +
                         "".join(f'<td>{scores["average"][x]:.3f}</td>'
                                 for x in ("mrr", "recall", "ndcg")) + '</tr>'
                         for m, scores in reports[split].items())
    current_page = ' aria-current="page"'
    split_links = " · ".join(f'<a href="/?{escape(urlencode({"q": query, "mode": mode, "split": s}))}'
                             f'#evaluation"{current_page if s == split else ""}>'
                             f'{s.title()}</a>' for s in reports)
    results = "".join(items) or ("<p>No matching passages.</p>" if query else
                                 "<p>Enter a query or try a benchmark-style example.</p>")
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CiteBench | Evidence search</title><style>{CSS}</style>
<main>
<header><p class="tag">Local search evaluation lab</p>
<h1>CiteBench</h1><p>Find a passage. Trace it to the source. Measure ranking quality.</p></header>
<section aria-label="Search"><form method="get">
<div class="inputs"><label>Evidence query <input name="q" value="{escape(query)}" maxlength="300"
placeholder="e.g. how to avoid duplicate callbacks" required></label>
<label>Retriever <select name="mode">{options}</select></label>
<input type="hidden" name="split" value="{escape(split)}"><button type="submit">Search</button></div>
<ul class="examples">{examples}</ul></form></section>
<section aria-labelledby="results"><h2 id="results">Ranked passages</h2>{results}</section>
<section class="evaluation" aria-labelledby="evaluation"><h2 id="evaluation">Benchmark</h2>
<nav aria-label="Benchmark split">{split_links}</nav>
<table><caption>{counts[split]} labeled {split} queries; top 5 passages</caption>
<thead><tr><th scope="col">Retriever</th><th scope="col">MRR</th>
<th scope="col">Recall</th><th scope="col">nDCG</th></tr></thead><tbody>{evaluation}</tbody></table>
<p><small>Original synthetic corpus. Scores compare retrieval on these labels, not generated answers.</small></p></section>
</main></html>"""

def render_source(index: Index, pid: str, query: str, mode: str, split: str) -> str:
    selected = index.passages[pid]
    back = escape(urlencode({"q": query, "mode": mode, "split": split}))
    source_blocks = []
    for p in sorted(index.passages.values(), key=lambda x: x.line_start):
        if p.source != selected.source:
            continue
        mark = ' id="hit" class="chosen"' if p.id == selected.id else ""
        source_blocks.append(
            f'<article{mark}><span class="rank">LINES {p.line_start}–{p.line_end}</span>'
            f'<blockquote>{escape(p.text)}</blockquote></article>')
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(selected.title)} | CiteBench source</title><style>{CSS}</style>
<main><a href="/?{back}">Back to search</a><header><p class="tag">Source document</p>
<h1>{escape(selected.title)}</h1><p><code>{escape(selected.source)}</code></p></header>
{"".join(source_blocks)}</main></html>"""


def handler_for(index: Index, labels: list[Judgement]) -> type[BaseHTTPRequestHandler]:
    splits = {s: [row for row in labels if row.split == s] for s in ("dev", "test")}
    counts = {split: len(rows) for split, rows in splits.items()}
    reports = {split: benchmark(index, rows, MODES, 5) for split, rows in splits.items() if rows}
    if not reports:
        raise ValueError("no benchmark queries")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            # Avoid echoing the query to logs.
            return

        def do_GET(self) -> None:
            if len(self.path) > 4_096:
                self.send_error(414)
                return
            path = urlsplit(self.path)
            if path.path not in {"/", "/source"}:
                self.send_error(404)
                return
            try:
                params = parse_qs(path.query, max_num_fields=12)
            except ValueError:
                self.send_error(400)
                return
            query = params.get("q", [""])[0][:300].strip()
            mode = params.get("mode", ["hybrid"])[0]
            if mode not in MODES:
                mode = "hybrid"
            split = params.get("split", ["test"])[0]
            if split not in reports:
                split = next(iter(reports))
            if path.path == "/source":
                pid = params.get("id", [""])[0]
                if pid not in index.passages:
                    self.send_error(404)
                    return
                page = render_source(index, pid, query, mode, split)
            else:
                page = render(index, query, mode, reports, split, counts)
            body = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; "
                             "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def serve(index: Index, labels: list[Judgement], port: int) -> None:
    with ThreadingHTTPServer(("127.0.0.1", port), handler_for(index, labels)) as server:
        print(f"CiteBench dashboard: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
