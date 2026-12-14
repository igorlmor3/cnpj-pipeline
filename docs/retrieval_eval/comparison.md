# Comparação das buscas: BM25, densa, híbrida e com reranker

Gerado em 2026-12-14 por `python -m cnpj_pipeline.agent.retrieval_compare`. 425 trechos; versão do corpus `fa704ac9f089`. Mesmas perguntas e mesma regra de relevância de `retrieval_eval`. Fusão por RRF com k = 60 e 20 candidatos por busca, fixados antes da medição.

## Público `public` (o que o visitante vê)

| Busca | dev: acerto @1 / @3 / @5 | dev: MRR@5 | reservado: acerto @1 / @3 / @5 | reservado: MRR@5 | ms por pergunta |
|---|---|---|---|---|---|
| bm25 | 12 / 16 / 19 de 22 | 0,668 | 11 / 14 / 15 de 20 | 0,621 | 0,3 |
| bm25 + rerank BAAI/bge-reranker-v2-m3-int8 | 14 / 18 / 20 de 22 | 0,742 | 12 / 17 / 18 de 20 | 0,727 | 15427,5 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 4 / 7 / 10 de 22 | 0,274 | 2 / 4 / 5 de 20 | 0,163 | 17,0 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 8 / 14 / 16 de 22 | 0,498 | 6 / 12 / 12 de 20 | 0,433 | 17,4 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 + rerank BAAI/bge-reranker-v2-m3-int8 | 15 / 18 / 20 de 22 | 0,758 | 12 / 17 / 18 de 20 | 0,727 | 14515,6 |
| densa minishlab/potion-multilingual-128M | 4 / 10 / 11 de 22 | 0,312 | 5 / 6 / 7 de 20 | 0,285 | 7,0 |
| híbrida bm25 + minishlab/potion-multilingual-128M | 8 / 15 / 17 de 22 | 0,526 | 6 / 13 / 14 de 20 | 0,471 | 7,0 |
| híbrida bm25 + minishlab/potion-multilingual-128M + rerank BAAI/bge-reranker-v2-m3-int8 | 15 / 18 / 20 de 22 | 0,765 | 12 / 16 / 18 de 20 | 0,722 | 14721,3 |
| densa intfloat/multilingual-e5-large | 14 / 20 / 22 de 22 | 0,770 | 8 / 14 / 18 de 20 | 0,570 | 98,2 |
| híbrida bm25 + intfloat/multilingual-e5-large | 13 / 19 / 21 de 22 | 0,735 | 12 / 16 / 17 de 20 | 0,702 | 95,3 |
| híbrida bm25 + intfloat/multilingual-e5-large + rerank BAAI/bge-reranker-v2-m3-int8 | 16 / 19 / 20 de 22 | 0,789 | 12 / 16 / 18 de 20 | 0,703 | 15054,3 |

## Todos os públicos

| Busca | dev: acerto @1 / @3 / @5 | dev: MRR@5 | reservado: acerto @1 / @3 / @5 | reservado: MRR@5 | ms por pergunta |
|---|---|---|---|---|---|
| bm25 | 11 / 16 / 18 de 24 | 0,569 | 10 / 17 / 18 de 24 | 0,552 | 0,3 |
| bm25 + rerank BAAI/bge-reranker-v2-m3-int8 | 15 / 19 / 21 de 24 | 0,720 | 15 / 20 / 22 de 24 | 0,739 | 15427,5 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 5 / 7 / 8 de 24 | 0,253 | 3 / 6 / 8 de 24 | 0,206 | 17,0 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 8 / 12 / 16 de 24 | 0,440 | 7 / 14 / 16 de 24 | 0,449 | 17,4 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 + rerank BAAI/bge-reranker-v2-m3-int8 | 17 / 19 / 21 de 24 | 0,764 | 15 / 20 / 22 de 24 | 0,739 | 14515,6 |
| densa minishlab/potion-multilingual-128M | 2 / 10 / 11 de 24 | 0,240 | 7 / 9 / 10 de 24 | 0,342 | 7,0 |
| híbrida bm25 + minishlab/potion-multilingual-128M | 7 / 12 / 14 de 24 | 0,406 | 9 / 15 / 18 de 24 | 0,522 | 7,0 |
| híbrida bm25 + minishlab/potion-multilingual-128M + rerank BAAI/bge-reranker-v2-m3-int8 | 15 / 19 / 21 de 24 | 0,722 | 15 / 19 / 22 de 24 | 0,735 | 14721,3 |
| densa intfloat/multilingual-e5-large | 14 / 20 / 22 de 24 | 0,699 | 8 / 13 / 21 de 24 | 0,487 | 98,2 |
| híbrida bm25 + intfloat/multilingual-e5-large | 13 / 18 / 21 de 24 | 0,649 | 11 / 18 / 21 de 24 | 0,624 | 95,3 |
| híbrida bm25 + intfloat/multilingual-e5-large + rerank BAAI/bge-reranker-v2-m3-int8 | 18 / 19 / 21 de 24 | 0,783 | 15 / 19 / 22 de 24 | 0,733 | 15054,3 |

## Pergunta a pergunta contra o BM25 (acerto nos 3 primeiros)

Ganha: a busca acerta e o BM25 não. Perde: o contrário. p: teste do sinal sobre as discordantes.

| Busca | dev public | dev all | reservado public | reservado all |
|---|---|---|---|---|
| bm25 + rerank BAAI/bge-reranker-v2-m3-int8 | +2 / -0 (p 0,50) | +3 / -0 (p 0,25) | +3 / -0 (p 0,25) | +3 / -0 (p 0,25) |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | +1 / -10 (p 0,01) | +1 / -10 (p 0,01) | +0 / -10 (p 0,00) | +0 / -11 (p 0,00) |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | +2 / -4 (p 0,69) | +1 / -5 (p 0,22) | +1 / -3 (p 0,62) | +1 / -4 (p 0,38) |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 + rerank BAAI/bge-reranker-v2-m3-int8 | +2 / -0 (p 0,50) | +3 / -0 (p 0,25) | +3 / -0 (p 0,25) | +3 / -0 (p 0,25) |
| densa minishlab/potion-multilingual-128M | +1 / -7 (p 0,07) | +2 / -8 (p 0,11) | +0 / -8 (p 0,01) | +0 / -8 (p 0,01) |
| híbrida bm25 + minishlab/potion-multilingual-128M | +0 / -1 (p 1,00) | +1 / -5 (p 0,22) | +1 / -2 (p 1,00) | +1 / -3 (p 0,62) |
| híbrida bm25 + minishlab/potion-multilingual-128M + rerank BAAI/bge-reranker-v2-m3-int8 | +2 / -0 (p 0,50) | +3 / -0 (p 0,25) | +2 / -0 (p 0,50) | +2 / -0 (p 0,50) |
| densa intfloat/multilingual-e5-large | +5 / -1 (p 0,22) | +5 / -1 (p 0,22) | +3 / -3 (p 1,00) | +2 / -6 (p 0,29) |
| híbrida bm25 + intfloat/multilingual-e5-large | +4 / -1 (p 0,38) | +3 / -1 (p 0,62) | +2 / -0 (p 0,50) | +1 / -0 (p 1,00) |
| híbrida bm25 + intfloat/multilingual-e5-large + rerank BAAI/bge-reranker-v2-m3-int8 | +3 / -0 (p 0,25) | +3 / -0 (p 0,25) | +2 / -0 (p 0,50) | +2 / -0 (p 0,50) |

Resultados de público não permitido, somando todas as buscas e conjuntos: 0.

## Preparo

| Busca | Segundos para preparar os vetores dos trechos |
|---|---|
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 13,9 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 13,9 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 + rerank BAAI/bge-reranker-v2-m3-int8 | 13,9 |
| densa minishlab/potion-multilingual-128M | 0,3 |
| híbrida bm25 + minishlab/potion-multilingual-128M | 0,3 |
| híbrida bm25 + minishlab/potion-multilingual-128M + rerank BAAI/bge-reranker-v2-m3-int8 | 0,3 |
| densa intfloat/multilingual-e5-large | 421,1 |
| híbrida bm25 + intfloat/multilingual-e5-large | 421,1 |
| híbrida bm25 + intfloat/multilingual-e5-large + rerank BAAI/bge-reranker-v2-m3-int8 | 421,1 |
