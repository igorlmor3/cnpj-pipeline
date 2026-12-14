"""Compara buscas pelas mesmas perguntas: BM25, densa, hibrida (RRF) e com reranker.

    pip install -e ".[dense]"
    python -m cnpj_pipeline.agent.retrieval_compare --root . \\
        --embedder sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 \\
        --reranker BAAI/bge-reranker-v2-m3-int8

Cada configuracao roda os dois conjuntos de `retrieval_cases` (dev e reservado) nos dois publicos,
com a mesma regra de relevancia de `retrieval_eval`. Alem das metricas absolutas, o relatorio
compara cada configuracao com o BM25 pergunta a pergunta (acerto nos 3 primeiros): quantas ela ganha,
quantas perde e o p-valor do teste do sinal sobre as discordantes. Com 20 a 24 perguntas por conjunto,
o intervalo de cada metrica e largo; a comparacao pareada e a que separa melhora de ruido.

Os parametros da fusao (RRF_K, CANDIDATES) estao fixos antes da medicao e nao sao ajustados olhando
para nenhum dos conjuntos. A latencia e por pergunta, com o modelo ja carregado e os vetores dos
trechos ja calculados.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from math import comb
from pathlib import Path

from cnpj_pipeline.agent.hybrid import CANDIDATES, RRF_K, DenseIndex, Embedder, HybridRetriever, Reranker
from cnpj_pipeline.agent.retrieval import AUDIENCES, PUBLIC, Chunk, Hit, Retriever, build_index
from cnpj_pipeline.agent.retrieval_cases import SUITES
from cnpj_pipeline.agent.retrieval_eval import (
    Outcome,
    corpus_fingerprint,
    evaluate_retrieval,
    summarize_retrieval,
)

AUDIENCE_SETS = {"public": frozenset({PUBLIC}), "all": AUDIENCES}
SUITE_NAMES = ("dev", "reservado")  # o conjunto que junta os dois repetiria as perguntas
BASELINE = "bm25"


class Timed:
    """Mede o tempo de cada busca de outra busca."""

    def __init__(self, inner: Retriever) -> None:
        self.inner = inner
        self.seconds: list[float] = []

    def search(self, query: str, *, audiences: Iterable[str], k: int = 4) -> list[Hit]:
        start = time.perf_counter()
        hits = self.inner.search(query, audiences=audiences, k=k)
        self.seconds.append(time.perf_counter() - start)
        return hits


@dataclass
class Run:
    config: str
    suite: str
    audience: str
    outcomes: list[Outcome]


@dataclass
class ConfigResult:
    config: str
    runs: list[Run] = field(default_factory=list)
    ms_per_query: float = 0.0
    setup_seconds: float = 0.0


def sign_test(wins: int, losses: int) -> float:
    """P-valor bilateral exato do teste do sinal sobre as perguntas em que as buscas discordam."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n
    return min(1.0, 2 * tail)


def _hit3(o: Outcome) -> bool:
    return o.rank is not None and o.rank <= 3


def paired(base: list[Outcome], other: list[Outcome]) -> tuple[int, int]:
    """(ganhos, perdas) de `other` sobre `base` no acerto nos 3 primeiros, so nas perguntas com fonte."""
    by_id = {o.id: o for o in base}
    wins = losses = 0
    for o in other:
        b = by_id[o.id]
        if not (o.answerable and b.answerable):
            continue
        wins += _hit3(o) and not _hit3(b)
        losses += _hit3(b) and not _hit3(o)
    return wins, losses


def evaluate_config(
    name: str, retriever: Retriever, chunks: list[Chunk], setup_seconds: float
) -> ConfigResult:
    timed = Timed(retriever)
    result = ConfigResult(name, setup_seconds=setup_seconds)
    for suite in SUITE_NAMES:
        cases = SUITES[suite]
        for audience, allowed in AUDIENCE_SETS.items():
            outcomes = evaluate_retrieval(cases, timed, chunks, audiences=allowed)
            result.runs.append(Run(name, suite, audience, outcomes))
    result.ms_per_query = statistics.median(timed.seconds) * 1000 if timed.seconds else 0.0
    return result


def build_configs(
    chunks: list[Chunk],
    bm25: Retriever,
    embedders: Sequence[Embedder],
    rerankers: Sequence[Reranker],
    *,
    window: int | None = None,
) -> Iterable[tuple[str, Retriever, float]]:
    """(nome, busca, segundos de preparo). O preparo da busca densa e o calculo dos vetores dos
    trechos (ou a leitura deles do cache)."""
    yield BASELINE, bm25, 0.0
    for reranker in rerankers:
        yield f"bm25 + rerank {reranker.name}", HybridRetriever([bm25], reranker=reranker), 0.0
    for embedder in embedders:
        start = time.perf_counter()
        dense = DenseIndex(chunks, embedder)
        setup = time.perf_counter() - start
        yield f"densa {embedder.name}", dense, setup
        yield f"híbrida bm25 + {embedder.name}", HybridRetriever([bm25, dense]), setup
        for reranker in rerankers:
            yield (
                f"híbrida bm25 + {embedder.name} + rerank {reranker.name}",
                HybridRetriever([bm25, dense], reranker=reranker),
                setup,
            )
        if window:
            start = time.perf_counter()
            windowed = DenseIndex(chunks, embedder, window=window)
            setup = time.perf_counter() - start
            label = f"{embedder.name}, janelas de {window} palavras"
            yield f"densa {label}", windowed, setup
            yield f"híbrida bm25 + {label}", HybridRetriever([bm25, windowed]), setup


def _pct(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",") + "%"


def _num(value: float, digits: int = 3) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def render(results: list[ConfigResult], *, generated_on: str, fingerprint: str, chunks: int) -> str:
    base = {(r.suite, r.audience): r.outcomes for r in results[0].runs}
    out = [
        "# Comparação das buscas: BM25, densa, híbrida e com reranker",
        "",
        f"Gerado em {generated_on} por `python -m cnpj_pipeline.agent.retrieval_compare`. "
        f"{chunks} trechos; versão do corpus `{fingerprint}`. Mesmas perguntas e mesma regra de "
        "relevância de `retrieval_eval`. Fusão por RRF com k = "
        f"{RRF_K} e {CANDIDATES} candidatos por busca, fixados antes da medição.",
        "",
    ]
    for audience, title in (
        ("public", "Público `public` (o que o visitante vê)"),
        ("all", "Todos os públicos"),
    ):
        out += [
            f"## {title}",
            "",
            "| Busca | dev: acerto @1 / @3 / @5 | dev: MRR@5 | reservado: acerto @1 / @3 / @5 "
            "| reservado: MRR@5 | ms por pergunta |",
            "|---|---|---|---|---|---|",
        ]
        for res in results:
            cells = []
            for suite in SUITE_NAMES:
                run = next(r for r in res.runs if r.suite == suite and r.audience == audience)
                s = summarize_retrieval(run.outcomes)
                cells += [
                    f"{s.hit_at[1]} / {s.hit_at[3]} / {s.hit_at[5]} de {s.answerable}",
                    _num(s.mrr),
                ]
            out.append(f"| {res.config} | " + " | ".join(cells) + f" | {_num(res.ms_per_query, 1)} |")
        out.append("")
    out += [
        "## Pergunta a pergunta contra o BM25 (acerto nos 3 primeiros)",
        "",
        "Ganha: a busca acerta e o BM25 não. Perde: o contrário. p: teste do sinal sobre as discordantes.",
        "",
        "| Busca | dev public | dev all | reservado public | reservado all |",
        "|---|---|---|---|---|",
    ]
    for res in results[1:]:
        cells = []
        for suite in SUITE_NAMES:
            for audience in AUDIENCE_SETS:
                run = next(r for r in res.runs if r.suite == suite and r.audience == audience)
                wins, losses = paired(base[(suite, audience)], run.outcomes)
                cells.append(f"+{wins} / -{losses} (p {_num(sign_test(wins, losses), 2)})")
        out.append(f"| {res.config} | " + " | ".join(cells) + " |")
    leaked = sum(o.leaked for res in results for run in res.runs for o in run.outcomes)
    out += [
        "",
        f"Resultados de público não permitido, somando todas as buscas e conjuntos: {leaked}.",
        "",
        "## Preparo",
        "",
        "| Busca | Segundos para preparar os vetores dos trechos |",
        "|---|---|",
    ]
    out += [f"| {res.config} | {_num(res.setup_seconds, 1)} |" for res in results if res.setup_seconds]
    out.append("")
    return "\n".join(out)


def results_json(results: list[ConfigResult], *, generated_on: str, fingerprint: str) -> str:
    payload = {
        "generated_on": generated_on,
        "corpus": fingerprint,
        "rrf_k": RRF_K,
        "candidates": CANDIDATES,
        "configs": [
            {
                "config": res.config,
                "ms_per_query": res.ms_per_query,
                "setup_seconds": res.setup_seconds,
                "runs": [
                    {"suite": r.suite, "audience": r.audience, "cases": [asdict(o) for o in r.outcomes]}
                    for r in res.runs
                ],
            }
            for res in results
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compara BM25, busca densa, hibrida e reranker.")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--embedder", action="append", default=[], help="modelo de embedding do fastembed")
    parser.add_argument("--reranker", action="append", default=[], help="cross-encoder do fastembed")
    parser.add_argument(
        "--window", type=int, help="tambem avalia cada embedder com os trechos em janelas de N palavras"
    )
    parser.add_argument("--out", type=Path, default=Path("docs/retrieval_eval/comparison.md"))
    parser.add_argument("--cache-dir", type=Path, default=Path("build/embeddings"))
    args = parser.parse_args(argv)

    from cnpj_pipeline.agent.local_models import FastEmbedEmbedder, FastEmbedReranker

    index, sources = build_index(args.root)
    chunks = list(index.chunks)
    embedders: list[Embedder] = [FastEmbedEmbedder(n, cache_dir=args.cache_dir) for n in args.embedder]
    rerankers: list[Reranker] = [FastEmbedReranker(n) for n in args.reranker]

    results = []
    for name, retriever, setup in build_configs(chunks, index, embedders, rerankers, window=args.window):
        print(f"avaliando: {name}", flush=True)
        results.append(evaluate_config(name, retriever, chunks, setup))

    generated_on = datetime.now(UTC).date().isoformat()
    fingerprint = corpus_fingerprint(sources)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        render(results, generated_on=generated_on, fingerprint=fingerprint, chunks=len(chunks)),
        encoding="utf-8",
    )
    args.out.with_suffix(".json").write_text(
        results_json(results, generated_on=generated_on, fingerprint=fingerprint), encoding="utf-8"
    )
    leaked = sum(o.leaked for res in results for run in res.runs for o in run.outcomes)
    print(f"relatório em {args.out}; resultados de público não permitido: {leaked}")
    return 0 if leaked == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
