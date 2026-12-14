"""Busca densa, fusao com o BM25 e reordenacao por um modelo de relevancia, com o mesmo controle de acesso.

O BM25 (`retrieval.BM25Index`) acerta quando a pergunta usa as palavras do documento. Quem pergunta
nem sempre usa: "o visitante ve o que quando o modelo nao consulta nada?" contra um trecho que fala
em "recusa fixa". Este modulo junta tres pecas que atacam isso, cada uma opcional e medida em
`retrieval_compare`:

- `DenseIndex`: vetores (embeddings) dos trechos e similaridade de cosseno com o vetor da pergunta.
- `HybridRetriever`: funde as listas do BM25 e da busca densa por Reciprocal Rank Fusion (RRF), que
  usa so a posicao em cada lista e dispensa calibrar escalas de pontuacao diferentes.
- `Reranker`: um modelo que le a pergunta e cada trecho juntos (cross-encoder) e reordena os
  primeiros candidatos.

Controle de acesso: o filtro por publico roda antes de qualquer pontuacao, em cada peca. O
`DenseIndex` so calcula similaridade para os trechos visiveis, a fusao so recebe listas ja
filtradas e o reranker so ve esses candidatos. Nenhum trecho de outro publico entra em nenhuma
conta, e o resultado para o publico `public` e o mesmo com ou sem trechos internos no indice.

Python puro: os modelos entram por dois protocolos (`Embedder`, `Reranker`); as implementacoes com
modelos ONNX estao em `cnpj_pipeline.agent.local_models`, no extra `dense`.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Protocol

from cnpj_pipeline.agent.retrieval import AUDIENCES, Chunk, Hit, Retriever

RRF_K = 60  # constante do artigo original do RRF (Cormack et al., 2009); nao ajustada aqui
CANDIDATES = 20  # quantos resultados cada busca entrega a fusao, e quantos o reranker reordena


class Embedder(Protocol):
    """Transforma textos em vetores. Pergunta e trecho podem receber tratamentos diferentes (os
    modelos E5, por exemplo, esperam os prefixos "query: " e "passage: ")."""

    name: str

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class Reranker(Protocol):
    """Pontua cada trecho lido junto com a pergunta; maior e mais relevante."""

    name: str

    def score(self, query: str, texts: Sequence[str]) -> list[float]: ...


def passage_text(chunk: Chunk) -> str:
    """O texto que representa um trecho para os modelos: o caminho de titulos e o corpo, como no
    BM25, onde o titulo tambem conta."""
    return f"{chunk.heading}\n\n{chunk.text}" if chunk.heading else chunk.text


def _normalize(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    return [x / norm for x in vector] if norm > 0 else [0.0 for _ in vector]


class DenseIndex:
    """Vetores normalizados dos trechos; a busca e o produto interno com o vetor da pergunta."""

    def __init__(self, chunks: Iterable[Chunk], embedder: Embedder) -> None:
        self.chunks: tuple[Chunk, ...] = tuple(chunks)
        for chunk in self.chunks:
            if chunk.audience not in AUDIENCES:
                raise ValueError(f"publico desconhecido em {chunk.id}: {chunk.audience!r}")
        self.embedder = embedder
        vectors = embedder.embed_documents([passage_text(c) for c in self.chunks])
        if len(vectors) != len(self.chunks):
            raise ValueError("o modelo devolveu um numero de vetores diferente do de trechos")
        self._vectors = [_normalize(v) for v in vectors]

    def search(self, query: str, *, audiences: Iterable[str], k: int = 4) -> list[Hit]:
        allowed = frozenset(audiences) & AUDIENCES
        visible = [i for i, c in enumerate(self.chunks) if c.audience in allowed]
        if not visible or k <= 0:
            return []
        q = _normalize(self.embedder.embed_query(query))
        scored = [(i, sum(a * b for a, b in zip(q, self._vectors[i], strict=True))) for i in visible]
        ranked = sorted(scored, key=lambda item: (-item[1], item[0]))[:k]
        return [Hit(self.chunks[i], score, rank) for rank, (i, score) in enumerate(ranked, 1)]


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[Hit]], *, rrf_k: int = RRF_K
) -> list[tuple[Chunk, float]]:
    """Soma de 1 / (rrf_k + posicao) de cada trecho em cada lista. Empate: o trecho que aparece
    primeiro na primeira lista em que aparece, para o resultado nao depender de ordem de dicionario."""
    scores: dict[str, float] = {}
    chunks: dict[str, Chunk] = {}
    first_seen: dict[str, tuple[int, int]] = {}
    for list_no, hits in enumerate(rankings):
        for hit in hits:
            cid = hit.chunk.id
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (rrf_k + hit.rank)
            chunks.setdefault(cid, hit.chunk)
            first_seen.setdefault(cid, (list_no, hit.rank))
    order = sorted(scores, key=lambda cid: (-scores[cid], first_seen[cid]))
    return [(chunks[cid], scores[cid]) for cid in order]


class HybridRetriever:
    """Candidatos de uma ou mais buscas, fundidos por RRF e, se houver reranker, reordenados por ele.

    Com uma busca so e um reranker, e a reordenacao pura (BM25 + reranker). Cada busca recebe os
    publicos permitidos e devolve so trechos desses publicos; o reranker so ve esses candidatos."""

    def __init__(
        self,
        retrievers: Sequence[Retriever],
        *,
        reranker: Reranker | None = None,
        candidates: int = CANDIDATES,
        rrf_k: int = RRF_K,
    ) -> None:
        if not retrievers:
            raise ValueError("informe ao menos uma busca")
        self.retrievers = tuple(retrievers)
        self.reranker = reranker
        self.candidates = candidates
        self.rrf_k = rrf_k

    def search(self, query: str, *, audiences: Iterable[str], k: int = 4) -> list[Hit]:
        allowed = frozenset(audiences) & AUDIENCES
        if not allowed or k <= 0:
            return []
        rankings = [r.search(query, audiences=allowed, k=self.candidates) for r in self.retrievers]
        fused = reciprocal_rank_fusion(rankings, rrf_k=self.rrf_k)[: self.candidates]
        # Defesa em profundidade: uma busca externa mal implementada nao vaza trecho por aqui.
        fused = [(c, s) for c, s in fused if c.audience in allowed]
        if self.reranker is not None and fused:
            scores = self.reranker.score(query, [passage_text(c) for c, _ in fused])
            if len(scores) != len(fused):
                raise ValueError("o reranker devolveu um numero de notas diferente do de candidatos")
            order = sorted(range(len(fused)), key=lambda i: (-scores[i], i))
            fused = [(fused[i][0], float(scores[i])) for i in order]
        return [Hit(chunk, score, rank) for rank, (chunk, score) in enumerate(fused[:k], 1)]
