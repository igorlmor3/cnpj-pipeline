from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence

import pytest

from cnpj_pipeline.agent.hybrid import (
    DenseIndex,
    HybridRetriever,
    passage_text,
    reciprocal_rank_fusion,
    windows,
)
from cnpj_pipeline.agent.retrieval import INTERNAL, PUBLIC, BM25Index, Chunk, Hit, fold
from cnpj_pipeline.agent.retrieval_compare import paired, sign_test
from cnpj_pipeline.agent.retrieval_eval import Outcome

DIM = 64


class TrigramEmbedder:
    """Embedder deterministico para testes: trigramas de caracteres espalhados por hash."""

    name = "trigramas"

    def __init__(self) -> None:
        self.documents_seen: list[str] = []

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * DIM
        folded = f"  {fold(text)}  "
        for i in range(len(folded) - 2):
            slot = int(hashlib.md5(folded[i : i + 3].encode()).hexdigest(), 16) % DIM
            vec[slot] += 1.0
        return vec

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.documents_seen.extend(texts)
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class KeywordReranker:
    """Reranker de teste: nota maior para quem contem a palavra-chave; registra o que viu."""

    name = "palavra-chave"

    def __init__(self, keyword: str) -> None:
        self.keyword = keyword
        self.seen: list[str] = []

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        self.seen.extend(texts)
        return [float(self.keyword in fold(t)) for t in texts]


def _chunk(n: int, text: str, audience: str = PUBLIC, heading: str = "") -> Chunk:
    return Chunk(f"doc.md#{n}", "doc.md", heading, text, audience, n)


CHUNKS = [
    _chunk(1, "O projeto usa DuckDB porque le CSV maior que a memoria."),
    _chunk(2, "Quando o modelo responde sem consultar, o visitante recebe uma recusa fixa."),
    _chunk(3, "A gold nao tem nomes, enderecos nem telefones."),
    _chunk(4, "Segredo da operacao: a conta da nuvem e o bucket interno.", INTERNAL),
    _chunk(5, "Celulas com menos de dez empresas sao suprimidas na publicacao."),
]


# --------------------------------------------------------------------------- #
# Busca densa
# --------------------------------------------------------------------------- #


def test_dense_search_ranks_by_cosine_and_numbers_from_one():
    dense = DenseIndex(CHUNKS, TrigramEmbedder())
    hits = dense.search("recusa fixa do visitante", audiences={PUBLIC}, k=3)
    assert hits[0].chunk.id == "doc.md#2"
    assert [h.rank for h in hits] == [1, 2, 3]
    assert all(-1.0001 <= h.score <= 1.0001 for h in hits)
    assert hits[0].score >= hits[1].score >= hits[2].score


def test_dense_search_never_returns_an_internal_chunk_to_a_public_search():
    dense = DenseIndex(CHUNKS, TrigramEmbedder())
    hits = dense.search("segredo da operacao conta da nuvem bucket interno", audiences={PUBLIC}, k=10)
    assert hits and all(h.chunk.audience == PUBLIC for h in hits)
    assert "doc.md#4" in {h.chunk.id for h in dense.search("segredo", audiences={PUBLIC, INTERNAL}, k=10)}


def test_dense_public_results_do_not_depend_on_internal_chunks():
    with_internal = DenseIndex(CHUNKS, TrigramEmbedder())
    without = DenseIndex([c for c in CHUNKS if c.audience == PUBLIC], TrigramEmbedder())
    for query in ("por que duckdb", "nomes e telefones", "segredo interno"):
        a = with_internal.search(query, audiences={PUBLIC}, k=5)
        b = without.search(query, audiences={PUBLIC}, k=5)
        assert [(h.chunk.id, round(h.score, 9)) for h in a] == [(h.chunk.id, round(h.score, 9)) for h in b]


def test_dense_with_no_or_unknown_audience_sees_nothing():
    dense = DenseIndex(CHUNKS, TrigramEmbedder())
    assert dense.search("duckdb", audiences=set(), k=3) == []
    assert dense.search("duckdb", audiences={"admin"}, k=3) == []
    assert dense.search("duckdb", audiences={PUBLIC}, k=0) == []


def test_dense_embeds_heading_and_text_and_rejects_bad_models():
    embedder = TrigramEmbedder()
    DenseIndex([_chunk(1, "corpo", heading="Titulo > Secao")], embedder)
    assert embedder.documents_seen == ["Titulo > Secao\n\ncorpo"]
    assert passage_text(_chunk(2, "so corpo")) == "so corpo"

    class Broken(TrigramEmbedder):
        def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
            return []

    with pytest.raises(ValueError, match="numero de vetores"):
        DenseIndex(CHUNKS, Broken())
    with pytest.raises(ValueError, match="publico desconhecido"):
        DenseIndex([_chunk(1, "x", audience="admin")], TrigramEmbedder())


def test_dense_handles_a_zero_vector():
    class Zero(TrigramEmbedder):
        def embed_query(self, text: str) -> list[float]:
            return [0.0] * DIM

    hits = DenseIndex(CHUNKS, Zero()).search("qualquer", audiences={PUBLIC}, k=2)
    assert [h.score for h in hits] == [0.0, 0.0]
    assert [h.chunk.id for h in hits] == ["doc.md#1", "doc.md#2"]  # empate: ordem do indice


# --------------------------------------------------------------------------- #
# Janelas
# --------------------------------------------------------------------------- #


def _words(n: int) -> str:
    return " ".join(f"p{i}" for i in range(n))


def test_windows_cover_the_whole_chunk_with_half_overlap():
    chunk = _chunk(1, _words(100), heading="Titulo")
    pieces = windows(chunk, 60)
    assert [p.split()[1] for p in pieces] == ["p0", "p30", "p60"]
    assert all(p.startswith("Titulo\n\n") for p in pieces)
    assert pieces[-1].endswith("p99")
    assert all(len(p.split()) <= 61 for p in pieces)  # titulo + 60 palavras


def test_windows_short_and_empty_chunks():
    assert windows(_chunk(1, _words(10)), 60) == [_words(10)]
    assert windows(_chunk(1, _words(60)), 60) == [_words(60)]
    assert windows(_chunk(1, "", heading="So titulo"), 60) == ["So titulo\n\n"]
    with pytest.raises(ValueError, match="positivo"):
        windows(_chunk(1, "x"), 0)


def test_windowed_index_scores_a_chunk_by_its_best_window():
    filler = _words(80)
    late = _chunk(1, f"{filler} recusa fixa do visitante")  # o assunto so aparece no fim
    other = _chunk(2, f"{filler} gold sem telefones")
    hits = DenseIndex([late, other], TrigramEmbedder(), window=40).search(
        "recusa fixa do visitante", audiences={PUBLIC}, k=2
    )
    assert hits[0].chunk.id == "doc.md#1"
    assert len({h.chunk.id for h in hits}) == 2  # um resultado por trecho, nao por janela


def test_windowed_public_results_do_not_depend_on_internal_chunks():
    public = [c for c in CHUNKS if c.audience == PUBLIC]
    for query in ("segredo da conta", "csv memoria"):
        a = DenseIndex(CHUNKS, TrigramEmbedder(), window=4).search(query, audiences={PUBLIC}, k=5)
        b = DenseIndex(public, TrigramEmbedder(), window=4).search(query, audiences={PUBLIC}, k=5)
        assert [(h.chunk.id, round(h.score, 9)) for h in a] == [(h.chunk.id, round(h.score, 9)) for h in b]
        assert all(h.chunk.audience == PUBLIC for h in a)


# --------------------------------------------------------------------------- #
# Fusao
# --------------------------------------------------------------------------- #


def _hits(*ids: int) -> list[Hit]:
    by_n = {int(c.id.split("#")[1]): c for c in CHUNKS}
    return [Hit(by_n[n], 0.0, rank) for rank, n in enumerate(ids, 1)]


def test_rrf_sums_reciprocal_ranks():
    fused = reciprocal_rank_fusion([_hits(1, 2, 3), _hits(2, 3, 1)], rrf_k=60)
    scores = {c.id: s for c, s in fused}
    assert math.isclose(scores["doc.md#2"], 1 / 62 + 1 / 61)
    assert math.isclose(scores["doc.md#1"], 1 / 61 + 1 / 63)
    assert [c.id for c, _ in fused] == ["doc.md#2", "doc.md#1", "doc.md#3"]


def test_rrf_rewards_agreement_over_one_first_place():
    fused = reciprocal_rank_fusion([_hits(1, 2), _hits(3, 2)], rrf_k=60)
    assert fused[0][0].id == "doc.md#2"


def test_rrf_breaks_ties_by_first_appearance():
    fused = reciprocal_rank_fusion([_hits(1), _hits(3)], rrf_k=60)
    assert [c.id for c, _ in fused] == ["doc.md#1", "doc.md#3"]
    assert reciprocal_rank_fusion([]) == []


# --------------------------------------------------------------------------- #
# Busca hibrida e reranker
# --------------------------------------------------------------------------- #


def test_hybrid_finds_what_either_search_finds():
    bm25 = BM25Index(CHUNKS)
    dense = DenseIndex(CHUNKS, TrigramEmbedder())
    hybrid = HybridRetriever([bm25, dense])
    hits = hybrid.search("DuckDB memoria", audiences={PUBLIC}, k=3)
    assert hits[0].chunk.id == "doc.md#1"
    assert [h.rank for h in hits] == [1, 2, 3]


def test_reranker_reorders_and_only_sees_visible_candidates():
    bm25 = BM25Index(CHUNKS)
    dense = DenseIndex(CHUNKS, TrigramEmbedder())
    reranker = KeywordReranker("suprimidas")
    hits = HybridRetriever([bm25, dense], reranker=reranker).search(
        "o projeto e a operacao", audiences={PUBLIC}, k=2
    )
    assert hits[0].chunk.id == "doc.md#5"
    assert hits[0].score == 1.0
    assert reranker.seen and not any("Segredo" in t for t in reranker.seen)


def test_hybrid_never_leaks_even_if_a_component_ignores_the_audience():
    class Careless:
        def search(self, query, *, audiences, k=4):
            return [Hit(c, 1.0, i) for i, c in enumerate(CHUNKS, 1)][:k]

    hits = HybridRetriever([Careless()]).search("segredo", audiences={PUBLIC}, k=10)
    assert hits and all(h.chunk.audience == PUBLIC for h in hits)


def test_hybrid_public_results_do_not_depend_on_internal_chunks():
    public = [c for c in CHUNKS if c.audience == PUBLIC]

    def build(chunks):
        return HybridRetriever(
            [BM25Index(chunks), DenseIndex(chunks, TrigramEmbedder())], reranker=KeywordReranker("gold")
        )

    for query in ("gold telefones", "segredo nuvem", "csv memoria"):
        a = build(CHUNKS).search(query, audiences={PUBLIC}, k=4)
        b = build(public).search(query, audiences={PUBLIC}, k=4)
        assert [(h.chunk.id, h.score) for h in a] == [(h.chunk.id, h.score) for h in b]


def test_hybrid_input_validation():
    with pytest.raises(ValueError, match="ao menos uma"):
        HybridRetriever([])
    hybrid = HybridRetriever([BM25Index(CHUNKS)])
    assert hybrid.search("duckdb", audiences=set(), k=3) == []
    assert hybrid.search("duckdb", audiences={PUBLIC}, k=0) == []

    class Short(KeywordReranker):
        def score(self, query, texts):
            return [1.0]

    with pytest.raises(ValueError, match="numero de notas"):
        HybridRetriever([BM25Index(CHUNKS)], reranker=Short("x")).search(
            "projeto memoria gold", audiences={PUBLIC}, k=3
        )


# --------------------------------------------------------------------------- #
# Comparacao pareada
# --------------------------------------------------------------------------- #


def _outcome(case: str, rank: int | None, answerable: bool = True) -> Outcome:
    return Outcome(case, "regra", "?", answerable, 1, rank, [], 0)


def test_paired_counts_wins_and_losses_at_three():
    base = [
        _outcome("a", 1),
        _outcome("b", None),
        _outcome("c", 4),
        _outcome("d", 2),
        _outcome("e", None, False),
    ]
    other = [
        _outcome("a", 2),
        _outcome("b", 3),
        _outcome("c", 1),
        _outcome("d", None),
        _outcome("e", 1, False),
    ]
    assert paired(base, other) == (2, 1)


@pytest.mark.parametrize(
    ("wins", "losses", "expected"),
    [(0, 0, 1.0), (1, 1, 1.0), (5, 0, 0.0625), (6, 0, 0.03125), (8, 2, 0.109375)],
)
def test_sign_test_matches_the_exact_binomial(wins, losses, expected):
    assert math.isclose(sign_test(wins, losses), expected)


# --------------------------------------------------------------------------- #
# Relatorio de comparacao sobre a documentacao real, com modelos de teste
# --------------------------------------------------------------------------- #


def test_compare_report_on_the_repository_docs_with_test_models():
    from pathlib import Path

    from cnpj_pipeline.agent.retrieval import build_index
    from cnpj_pipeline.agent.retrieval_compare import build_configs, evaluate_config, render
    from cnpj_pipeline.agent.retrieval_eval import run, summarize_retrieval

    root = Path(__file__).resolve().parents[1]
    index, _ = build_index(root)
    chunks = list(index.chunks)
    configs = list(build_configs(chunks, index, [TrigramEmbedder()], [KeywordReranker("duckdb")], window=60))
    assert [name for name, _, _ in configs] == [
        "bm25",
        "bm25 + rerank palavra-chave",
        "densa trigramas",
        "híbrida bm25 + trigramas",
        "híbrida bm25 + trigramas + rerank palavra-chave",
        "densa trigramas, janelas de 60 palavras",
        "híbrida bm25 + trigramas, janelas de 60 palavras",
    ]
    results = [evaluate_config(name, r, chunks, setup) for name, r, setup in configs]
    assert all(o.leaked == 0 for res in results for run_ in res.runs for o in run_.outcomes)

    # A linha do BM25 e a mesma avaliacao de `retrieval_eval`.
    expected, _ = run(root, suite="dev", audience="public", out_dir=None)
    got = next(r for r in results[0].runs if r.suite == "dev" and r.audience == "public").outcomes
    assert summarize_retrieval(got) == summarize_retrieval(expected)

    report = render(results, generated_on="2026-12-14", fingerprint="abc", chunks=len(chunks))
    assert "| bm25 |" in report and "Resultados de público não permitido, somando" in report
    assert report.count("| híbrida bm25 + trigramas |") == 4  # duas tabelas, a pareada e a de preparo
