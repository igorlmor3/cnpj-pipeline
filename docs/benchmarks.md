# Tempos medidos do pipeline

Este documento junta os tempos de cinco execuções completas sobre meses reais (2026-07 a 2026-11) e a execução do mês 2026-10 na nuvem. Os números vêm dos manifestos de cada camada, publicados nos relatórios de qualidade de cada mês ([docs/quality/](quality/)), e das medições do Fargate em [infra/README.md](../infra/README.md#execução-medida-2026-10).

A amostra grande prevista no roadmap foi substituída pelos próprios meses reais: cada um tem cerca de 220 milhões de linhas e 26 GiB de CSV, mais do que qualquer amostra sintética que o gerador do projeto produziria.

## Execução local, por mês e por camada

Tempo de cada camada em segundos, com o download fora da conta (os zips já estavam no disco).

| Mês | Linhas na bronze | Bronze (s) | Silver (s) | Gold (s) | Verificações de qualidade (s) | Total | Linhas por segundo, de ponta a ponta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-07 | 218.827.030 | 183,8 | 1.560,2 | 828,1 | 85,3 | 44 min 17 s | 82.346 |
| 2026-08 | 220.339.195 | 180,2 | 1.482,7 | 641,7 | 86,0 | 39 min 51 s | 92.169 |
| 2026-09 | 222.197.007 | 187,7 | 1.443,5 | 529,3 | 84,5 | 37 min 25 s | 98.974 |
| 2026-10 | 223.636.289 | 316,4 | 1.777,1 | 1.032,7 | 85,8 | 53 min 32 s | 69.625 |
| 2026-11 | 225.450.104 | 185,4 | 1.305,8 | 271,0 | 77,8 | 30 min 40 s | 122.527 |

Mediana dos cinco meses: 39 min 51 s por mês, para cerca de 220 milhões de linhas.

O que os números mostram:

- A silver é a camada mais cara (de 57% a 74% do tempo das três camadas): é onde o texto vira tipo, as datas e os valores sentinela são tratados, a deduplicação acontece e as linhas inválidas vão para a quarentena. A tabela de estabelecimentos sozinha responde por quase dois terços do tempo da silver.
- A gold varia mais do que as outras camadas (de 271 s a 1.033 s com volumes quase iguais), porque o fato junta estabelecimentos, empresas e Simples e depende mais da memória livre e da carga da máquina no momento. A variação entre meses (de 31 a 54 minutos) vem da máquina, não do volume, que cresce menos de 1% ao mês; por isso a mediana é o número de referência.
- As 73 verificações de qualidade levam de 78 a 86 s em todos os meses, no máximo 4,2% do total.
- Nenhuma linha foi rejeitada na leitura dos CSV em nenhum dos cinco meses.

## Execução na nuvem (ECS Fargate, 2026-10)

| Item | Valor |
| --- | --- |
| Tarefa | 4 vCPUs, 16 GiB de memória |
| Tempo total | 2 h 23 min |
| Download dos dados da Receita | 1 h 20 min |
| Processamento (bronze, silver, gold e publicação no S3) | cerca de 1 h 03 min |
| Custo pelo preço de lista | cerca de US$ 0,60 |
| Linhas no fato publicado | 73.809.379, as mesmas da execução local, conferidas no Athena |

Na nuvem, o download é mais da metade do tempo. O processamento leva um pouco mais do que a mediana local, com 4 vCPUs.
