# Comparação das buscas: BM25, densa, híbrida e com reranker

Gerado em 2026-12-14 por `python -m cnpj_pipeline.agent.retrieval_compare`. 431 trechos; versão do corpus `75b84a1c7eb6`. Mesmas perguntas e mesma regra de relevância de `retrieval_eval`. Fusão por RRF com k = 60 e 20 candidatos por busca, fixados antes da medição.

## Público `public` (o que o visitante vê)

| Busca | dev: acerto @1 / @3 / @5 | dev: MRR@5 | reservado: acerto @1 / @3 / @5 | reservado: MRR@5 | ms por pergunta |
|---|---|---|---|---|---|
| bm25 | 12 / 16 / 19 de 22 | 0,668 | 11 / 14 / 15 de 20 | 0,621 | 0,2 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 4 / 7 / 10 de 22 | 0,274 | 2 / 4 / 5 de 20 | 0,163 | 16,0 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 8 / 14 / 16 de 22 | 0,498 | 5 / 12 / 12 de 20 | 0,408 | 15,6 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | 5 / 10 / 13 de 22 | 0,363 | 3 / 5 / 8 de 20 | 0,235 | 33,9 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | 10 / 18 / 20 de 22 | 0,644 | 6 / 12 / 15 de 20 | 0,460 | 37,2 |
| densa minishlab/potion-multilingual-128M | 4 / 10 / 11 de 22 | 0,312 | 5 / 6 / 7 de 20 | 0,285 | 5,8 |
| híbrida bm25 + minishlab/potion-multilingual-128M | 8 / 15 / 17 de 22 | 0,518 | 6 / 13 / 14 de 20 | 0,477 | 5,9 |
| densa minishlab/potion-multilingual-128M, janelas de 60 palavras | 3 / 12 / 13 de 22 | 0,320 | 4 / 6 / 8 de 20 | 0,262 | 15,4 |
| híbrida bm25 + minishlab/potion-multilingual-128M, janelas de 60 palavras | 13 / 17 / 18 de 22 | 0,686 | 6 / 12 / 13 de 20 | 0,435 | 15,3 |
| densa intfloat/multilingual-e5-large | 14 / 20 / 22 de 22 | 0,770 | 8 / 14 / 18 de 20 | 0,570 | 94,4 |
| híbrida bm25 + intfloat/multilingual-e5-large | 13 / 19 / 21 de 22 | 0,735 | 13 / 16 / 17 de 20 | 0,727 | 94,0 |
| densa intfloat/multilingual-e5-large, janelas de 60 palavras | 13 / 18 / 19 de 22 | 0,698 | 10 / 15 / 15 de 20 | 0,600 | 142,6 |
| híbrida bm25 + intfloat/multilingual-e5-large, janelas de 60 palavras | 14 / 18 / 21 de 22 | 0,757 | 13 / 15 / 16 de 20 | 0,702 | 151,1 |

## Todos os públicos

| Busca | dev: acerto @1 / @3 / @5 | dev: MRR@5 | reservado: acerto @1 / @3 / @5 | reservado: MRR@5 | ms por pergunta |
|---|---|---|---|---|---|
| bm25 | 11 / 16 / 18 de 24 | 0,569 | 10 / 17 / 18 de 24 | 0,552 | 0,2 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 5 / 7 / 8 de 24 | 0,253 | 3 / 6 / 8 de 24 | 0,206 | 16,0 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 8 / 12 / 16 de 24 | 0,438 | 7 / 14 / 16 de 24 | 0,449 | 15,6 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | 5 / 11 / 12 de 24 | 0,337 | 5 / 7 / 10 de 24 | 0,277 | 33,9 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | 11 / 18 / 19 de 24 | 0,594 | 9 / 15 / 20 de 24 | 0,527 | 37,2 |
| densa minishlab/potion-multilingual-128M | 2 / 10 / 11 de 24 | 0,240 | 7 / 9 / 10 de 24 | 0,342 | 5,8 |
| híbrida bm25 + minishlab/potion-multilingual-128M | 7 / 12 / 14 de 24 | 0,406 | 9 / 16 / 18 de 24 | 0,526 | 5,9 |
| densa minishlab/potion-multilingual-128M, janelas de 60 palavras | 3 / 13 / 13 de 24 | 0,292 | 8 / 9 / 12 de 24 | 0,381 | 15,4 |
| híbrida bm25 + minishlab/potion-multilingual-128M, janelas de 60 palavras | 10 / 17 / 19 de 24 | 0,567 | 9 / 15 / 16 de 24 | 0,487 | 15,3 |
| densa intfloat/multilingual-e5-large | 14 / 20 / 22 de 24 | 0,699 | 8 / 13 / 21 de 24 | 0,487 | 94,4 |
| híbrida bm25 + intfloat/multilingual-e5-large | 13 / 18 / 21 de 24 | 0,656 | 11 / 19 / 20 de 24 | 0,622 | 94,0 |
| densa intfloat/multilingual-e5-large, janelas de 60 palavras | 13 / 18 / 20 de 24 | 0,649 | 12 / 17 / 18 de 24 | 0,608 | 142,6 |
| híbrida bm25 + intfloat/multilingual-e5-large, janelas de 60 palavras | 15 / 18 / 20 de 24 | 0,692 | 13 / 18 / 19 de 24 | 0,635 | 151,1 |

## Pergunta a pergunta contra o BM25 (acerto nos 3 primeiros)

Ganha: a busca acerta e o BM25 não. Perde: o contrário. p: teste do sinal sobre as discordantes.

| Busca | dev public | dev all | reservado public | reservado all |
|---|---|---|---|---|
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | +1 / -10 (p 0,01) | +1 / -10 (p 0,01) | +0 / -10 (p 0,00) | +0 / -11 (p 0,00) |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | +2 / -4 (p 0,69) | +1 / -5 (p 0,22) | +1 / -3 (p 0,62) | +1 / -4 (p 0,38) |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | +2 / -8 (p 0,11) | +3 / -8 (p 0,23) | +0 / -9 (p 0,00) | +0 / -10 (p 0,00) |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | +3 / -1 (p 0,62) | +3 / -1 (p 0,62) | +1 / -3 (p 0,62) | +1 / -3 (p 0,62) |
| densa minishlab/potion-multilingual-128M | +1 / -7 (p 0,07) | +2 / -8 (p 0,11) | +0 / -8 (p 0,01) | +0 / -8 (p 0,01) |
| híbrida bm25 + minishlab/potion-multilingual-128M | +0 / -1 (p 1,00) | +1 / -5 (p 0,22) | +1 / -2 (p 1,00) | +1 / -2 (p 1,00) |
| densa minishlab/potion-multilingual-128M, janelas de 60 palavras | +0 / -4 (p 0,12) | +2 / -5 (p 0,45) | +0 / -8 (p 0,01) | +0 / -8 (p 0,01) |
| híbrida bm25 + minishlab/potion-multilingual-128M, janelas de 60 palavras | +1 / -0 (p 1,00) | +3 / -2 (p 1,00) | +1 / -3 (p 0,62) | +1 / -3 (p 0,62) |
| densa intfloat/multilingual-e5-large | +5 / -1 (p 0,22) | +5 / -1 (p 0,22) | +3 / -3 (p 1,00) | +2 / -6 (p 0,29) |
| híbrida bm25 + intfloat/multilingual-e5-large | +4 / -1 (p 0,38) | +3 / -1 (p 0,62) | +2 / -0 (p 0,50) | +2 / -0 (p 0,50) |
| densa intfloat/multilingual-e5-large, janelas de 60 palavras | +2 / -0 (p 0,50) | +3 / -1 (p 0,62) | +2 / -1 (p 1,00) | +3 / -3 (p 1,00) |
| híbrida bm25 + intfloat/multilingual-e5-large, janelas de 60 palavras | +2 / -0 (p 0,50) | +3 / -1 (p 0,62) | +1 / -0 (p 1,00) | +2 / -1 (p 1,00) |

Resultados de público não permitido, somando todas as buscas e conjuntos: 0.

## Preparo

| Busca | Segundos para preparar os vetores dos trechos |
|---|---|
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 0,5 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | 0,5 |
| densa sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | 34,2 |
| híbrida bm25 + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, janelas de 60 palavras | 34,2 |
| densa minishlab/potion-multilingual-128M | 0,1 |
| híbrida bm25 + minishlab/potion-multilingual-128M | 0,1 |
| densa minishlab/potion-multilingual-128M, janelas de 60 palavras | 0,5 |
| híbrida bm25 + minishlab/potion-multilingual-128M, janelas de 60 palavras | 0,5 |
| densa intfloat/multilingual-e5-large | 12,3 |
| híbrida bm25 + intfloat/multilingual-e5-large | 12,3 |
| densa intfloat/multilingual-e5-large, janelas de 60 palavras | 440,5 |
| híbrida bm25 + intfloat/multilingual-e5-large, janelas de 60 palavras | 440,5 |
