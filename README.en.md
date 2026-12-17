# cnpj-pipeline

Português: [README.md](README.md). The detailed documents under `docs/`, `infra/`, `orchestration/` and `site/` are written in Portuguese.

Batch ETL pipeline over the open CNPJ data (Brazil's company registry) published by the Receita Federal do Brasil. The goal of the project is to handle a large public dataset (target of 5 to 10 GB of raw data) with real data quality problems: files without headers, `;` separator, `ISO-8859-1` encoding, decimal comma, dates as text and sentinel values.

Status: public version live, with the site at https://igorlmor3.github.io/cnpj-pipeline/. The pipeline (raw, bronze, silver and gold) ran over five real months (2026-07 to 2026-11), more than 1.1 billion rows in total, with every quality check passing in each of them, and the gold layer was published on AWS (S3, Glue and Athena) and queried with SQL. The text-to-SQL agent was evaluated with the real model (held-out `validacao` set: 24 of 25 on the first run; `holdout` over five repetitions: 119 of 120) and its public API is deployed on AWS, with a per-visitor question limit, a spend ceiling and a kill switch. The React site (folder [site/](site/README.md)) is published on GitHub Pages, with the agent's recorded answers and a live question box. The pipeline running in the cloud (level 2, in an ECS Fargate task) was applied and measured with the 2026-10 month. The measured timings are in [docs/benchmarks.md](docs/benchmarks.md). On the frozen 100-question set, the agent got 95 right (95% interval from 88.8% to 97.8%). The comparison with Spark on AWS Glue confirmed the same result in all 9 tables and showed that, at this volume, DuckDB on one machine costs about 9 times less ([experiments/glue_spark/](experiments/glue_spark/README.md#resultado-medido-2026-10)).

## Data source

- Catalog: https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj
- Receita Federal file repository: https://arquivos.receitafederal.gov.br/ (Dados > Cadastros > CNPJ)

The files are published monthly as `.zip` archives with CSVs. The tables are Empresas (companies), Estabelecimentos (establishments) and Sócios (partners), split into several parts, plus the lookup tables Cnaes, Motivos, Municípios, Naturezas, Países, Qualificações and Simples.

The Receita changed the page layout and the file path in early 2026. The files sit in a public Nextcloud share accessed through WebDAV, and the script's default URL template follows that format (documented by the community package `rfbpy`). That pattern is the one used in the 2026-10 downloads. The template is configurable (`CNPJ_URL_TEMPLATE` or `--url-template`). The layout dictionary published alongside each month's files is the reference for the table schemas.

## Planned architecture

```
Receita Federal (zip/CSV)
        |
        v
data/raw      original files, immutable, with a manifest (size and SHA-256)
        |
        v
data/bronze   CSV converted to Parquet, no business rules, everything as text
        |
        v
data/silver   types fixed, dates and decimals handled, sentinels become null,
              rejected records go to a quarantine table
        |
        v
data/gold     dimensions, fact table per establishment and aggregated marts (for example,
              active establishments by municipality and CNAE)
```

The transformation engine is DuckDB. The decisions made and the ones still open are recorded in [docs/architecture.md](docs/architecture.md).

## Project overview

The project has five fronts. The pipeline, the AWS publishing (level 1), the analysis, and the agent with its public API and the published site already exist; AWS level 2 (the pipeline in an ECS Fargate task) is applied and was measured with one real month, and the [Roadmap](#roadmap) records each completed step.

1. **Data pipeline (implemented through the gold layer).** Resumable download, bronze, profiling, silver and gold, all tested with synthetic data and run in CI. The complete flow has already run over the real 2026-10 month.
2. **AWS publishing (levels 1 and 2 applied; level 2 was run and measured with one real month).** Done in two levels, in this order:
   - Level 1: the pipeline keeps running locally and publishes the Parquet files (bronze, silver and gold) to an S3 bucket, with the same partitioning by `reference_month`. An AWS Glue catalog and Athena queries allow running SQL over the data in the cloud. The infrastructure is described in Terraform (`infra/`), with an IAM user restricted to the bucket and a budget alert. The code has tests with simulated clients and the environment has already been applied in a real account, with the gold layer of the 2026-10 month published and queried in Athena. See [AWS publishing (level 1)](#aws-publishing-level-1).
   - Level 2: the pipeline runs in the cloud, in an ECS Fargate task. The task downloads the data from the Receita, runs the layers on its own working disk and publishes the gold layer to S3, with access through the task's IAM role, without keys. The code (task with a time limit and disk check, Receita access test and launcher), the `Dockerfile.cloud` image and the Terraform module were tested with simulated clients and applied in a real account. The 2026-10 month was processed end to end in the task (4 vCPUs, 16 GiB) in 2 h 23 min, of which 1 h 20 min was download, at about US$0.60 at list price, and the published gold layer has the same 73,809,379 rows in the fact table as the local run, checked in Athena. The steps and measurements are in [infra/README.md](infra/README.md#nível-2-o-pipeline-no-ecs-fargate).
3. **Analysis and insights (first version ready).** A report with the main findings about the company registry, generated from the gold layer, in [docs/analysis/2026-10.md](docs/analysis/2026-10.md): profile by size and legal nature, Simples and MEI by state, growth of openings by sector and the distortion that municipal elections cause in the openings series. The evolution across four months (2026-07 to 2026-10) has its own report in [docs/analysis/evolucao_2026-07_a_2026-10.md](docs/analysis/evolucao_2026-07_a_2026-10.md). The public site with charts is in [site/](site/README.md).
4. **AI agent for questions about the data (implemented, with a public API).** A text-to-SQL agent: the model receives the gold schema, writes a query, the query runs in read-only mode and the result is explained in natural language. Embeddings are restricted to small parts, such as searching by CNAE or legal nature description. The agent only sees allowed tables and every query goes through validation before it runs. The public API is a function on AWS Lambda with a limit of questions per visitor and per day, a spend ceiling and a kill switch; the deployment steps are in [infra/README.md](infra/README.md). The same tools, through the same guard, are also offered by a local [MCP server](#mcp-server), for use in Claude Code and other MCP clients.
5. **React site with Tailwind (published on GitHub Pages).** A public catalog-style page, with the analysis, charts built from precomputed aggregates and the question-answering agent. Static hosting, outside AWS, so it does not depend on the free plan's deadline. See [site/README.md](site/README.md).

Principles that apply to all fronts:

- **Privacy.** The partners table contains names of individuals. Any public output (analysis, site and agent) uses only aggregates and does not allow querying by person.
- **Low, controlled cost.** Cloud with a budget alert from day one, lowest-cost region, no NAT Gateway, a data-read limit per query in Athena and `terraform destroy` to tear the environment down. The public agent has a per-visitor question limit, a monthly spend ceiling at the model provider and example questions that work without calling the model.
- **Honesty about the state.** This README distinguishes what is implemented from what is planned, and numbers only enter the results section after they are measured.

The choices made for each decision, with the alternatives considered, are in [docs/architecture.md](docs/architecture.md).

## Repository structure

```
.
├── data/                  local data (not versioned)
│   ├── raw/
│   ├── bronze/
│   ├── silver/            typed Parquet, plus _quarantine/ with the rejected rows
│   └── gold/              dimensions, fact table and marts in Parquet, plus the month's manifest
├── docs/
│   ├── architecture.md    architecture decisions
│   ├── data_quality_rules.md   catalog of data quality problems and decisions
│   ├── agent_design.md    design of the text-to-SQL agent and its defenses
│   ├── agent_eval/        agent evaluation reports (counts, metrics and SQL)
│   ├── site_data.md       the site's JSON files and what makes the output safe to publish
│   ├── profiling/         reports generated by profiling (aggregates only)
│   ├── silver/            report of the rules applied in silver (counts only)
│   ├── gold/              report of the gold models and checks (counts only)
│   ├── quality/           cross-layer quality report and measured timings (counts only)
│   └── analysis/          analysis of the registry from the gold layer (aggregates only)
├── src/cnpj_pipeline/
│   ├── config.py          paths and configuration
│   ├── download.py        parameterized download with resume and manifest
│   ├── schemas.py         columns of each table (layout to validate against the month's dictionary)
│   ├── bronze.py          zip/CSV to Parquet with DuckDB
│   ├── profiling.py       data quality reports over bronze
│   ├── silver_rules.py    per-column cleaning and typing rules (provisional)
│   ├── silver.py          bronze to silver: types, cleaning, quarantine and deduplication
│   ├── gold_models.py    gold models in SQL: dimensions, fact table and marts
│   ├── gold.py            silver to gold: build, quality checks and manifest
│   ├── quality.py         quality checks over silver and across layers, and measured timings
│   ├── cloud/             publishing to S3 (publish.py) and tables/queries in Athena (athena.py)
│   ├── agent/             text-to-SQL agent: guard, context, executors, model client, loop, spend, evaluation, example-answer recorder, documentation search (BM25, dense and hybrid) and MCP server
│   ├── api/               function of the agent's public API: limits, budget, switch and packaging
│   ├── site_export.py     exports gold aggregates to JSON (the site's data)
│   ├── sample.py          generator of synthetic zips with planted defects
│   ├── orchestration.py   commands for each stage by mode (sample or real month), used by the DAG and to run several months
│   ├── evolution.py       compares consecutive monthly snapshots: new, removed and status changes (mart_movimentos)
│   ├── site_evolution.py  exports the cross-month series for the site (evolucao.json)
│   └── demo.py            sample, bronze, profiling, silver and gold end to end
├── orchestration/         Airflow in Docker Compose and the cnpj_monthly DAG
├── infra/                 AWS Terraform (bucket, Glue, Athena, IAM, budget and, optionally, the agent's API)
├── site/                  React and Tailwind site (Vite): reads the aggregated JSON files and calls the agent's API
├── tests/
├── .github/workflows/      ci.yml (Python and site tests) and pages.yml (site publishing)
├── Dockerfile
├── docker-compose.yml
└── pyproject.toml
```

## Quick demo (no downloads)

To see the whole pipeline working in a few seconds, without the real 8 GB:

```bash
python -m cnpj_pipeline.demo
```

The command generates synthetic zips in the format of the Receita's files, with deliberately planted defects (spaces at the edges, `;` and quotes inside text, decimals with a dot, zeroed and invalid dates, duplicate, orphan and invalid keys, rows with the wrong number of columns), converts everything to Parquet in bronze, runs profiling and builds the silver and gold layers. The output goes to `data/sample/`, separate from the real data. The reports in `data/sample/profiling/2000-01/` show the defects being found, `data/sample/silver_report/` shows what silver fixed and `data/sample/gold_report/` shows the gold models and checks. All the data is made up and does not correspond to real people or companies.

The same flow runs as an automated test in CI on every push.

## How to run

### With Docker

```bash
cp .env.example .env
docker compose build
docker compose run --rm pipeline python -m cnpj_pipeline.download --month 2026-11 --dry-run
docker compose run --rm pipeline python -m cnpj_pipeline.download --month 2026-11
docker compose run --rm pipeline pytest
```

### Without Docker

Requires Python 3.11 or higher.

```bash
python -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m cnpj_pipeline.download --month 2026-11 --dry-run
```

Code quality checks, the same ones as in CI: `ruff check .` (lint), `mypy` (types, configured in `pyproject.toml`, over all of `src/`) and `pytest -q`.

## Download

`python -m cnpj_pipeline.download` downloads the files of a reference month to `data/raw/<YYYY-MM>/`.

| Option | Description |
| --- | --- |
| `--month YYYY-MM` | Reference month (required) |
| `--tables T [T ...]` | Subset of tables, case-insensitive (default: all) |
| `--parts N` | Number of parts of the split tables (default: 10) |
| `--out-dir FOLDER` | Destination folder (default: `data/raw`) |
| `--url-template URL` | Template with `{month}` and `{filename}` (default: official WebDAV share) |
| `--share-token TOKEN` | WebDAV share token (default: `CNPJ_SHARE_TOKEN`; only sent to the official server) |
| `--workers N` | Parallel downloads; the official server limits large files (default: 2) |
| `--retries N` | Attempts per file (default: 8) |
| `--no-checksum` | Does not compute the SHA-256 |
| `--dry-run` | Lists the URLs without downloading |
| `--manifest-only` | Does not access the network: builds the manifest from the files already in the month's folder |

The official server sits behind a load balancer that sometimes answers empty or drops the connection, and downloading through the browser tends to hang without resuming. The script handles this: it resumes interrupted downloads (`.part` file and the HTTP `Range` header), retries with exponential backoff (including for empty responses and the 408/429 rate limits), checks the final size against `Content-Length` and writes `manifest.json` with the size and SHA-256 of each file. Parts that return 404 in split tables are skipped with a warning. If no part of a table is obtained, the script exits with a non-zero exit code.

To test the connection before the large download, download only the small tables: `python -m cnpj_pipeline.download --month 2026-10 --tables cnaes motivos`. If the official server is unavailable, `--url-template` accepts a third-party mirror with the same zips (for example, the Casa dos Dados mirror, `https://dados-abertos-rf-cnpj.casadosdados.com.br/arquivos/<folder-date>/{filename}`). The manifest stores the URL and SHA-256 of each downloaded file, but it does not prove that the mirror is identical to the original.

If the files were already downloaded manually, put them in `data/raw/<YYYY-MM>/` and run `python -m cnpj_pipeline.download --month YYYY-MM --manifest-only` to generate the manifest without accessing the network. Running the normal download with the same month also works: complete files are recognized, skipped and included in the manifest.

## Bronze layer

`python -m cnpj_pipeline.bronze --month YYYY-MM` reads the zips in `data/raw/<YYYY-MM>/` and writes Parquet to `data/bronze/<table>/reference_month=<YYYY-MM>/`.

| Option | Description |
| --- | --- |
| `--month YYYY-MM` | Reference month (required) |
| `--tables T [T ...]` | Subset of tables (default: all that have a zip in the folder) |
| `--force` | Redoes files that already exist in bronze (by default they are skipped) |
| `--memory-limit` | DuckDB memory limit; the excess spills to disk (default: 4GB) |
| `--threads N` | DuckDB threads (default: automatic) |
| `--max-reject-ratio` | Maximum fraction of rejected rows per file before failing (default: 0.001) |

Behavior:

- All columns are written as text. Typing and business rules are left to the silver layer.
- The latin-1 encoding is converted to UTF-8 while extracting the zip, byte by byte and without losing any character, and empty fields become NULL. The conversion is done in the pipeline because the real 2026-10 data carries C1 control bytes (`0x80` to `0x9F`) that DuckDB's latin-1 decoder refuses. These bytes are counted in the log and in the manifest (`control_chars`), kept in bronze and removed by the silver text rule.
- Each CSV is extracted from the zip in streaming mode to a temporary folder (`data/tmp`, deleted at the end), because DuckDB does not read CSV from inside a zip.
- Rows with the wrong number of columns or invalid quotes are not silently discarded: they go to `data/bronze/_rejects/` with the line number, the original text and the reason. If the fraction of rejected rows exceeds the limit, the file fails and the Parquet is removed.
- Before converting, the most frequent column count among the first 1000 records is compared with `schemas.py`. A few broken lines at the start do not fail the file, but a real layout change stops the processing with a clear message.
- The CSV dialect (separator, quotes, columns, encoding) is given explicitly to DuckDB, with no auto-detection. This is faster, deterministic and accepts files with LF or CRLF line endings.
- Each Parquet file includes `_source_file`, `_reference_month` and `_ingested_at`. The `reference_month=...` directory follows the Hive convention, so DuckDB also exposes `reference_month` when reading the whole folder.
- A manifest `data/bronze/_manifest_<month>.json` records rows, rejected rows, sizes and time of each file. These numbers feed the results table below.

The column names in `schemas.py` follow the historical layout and were validated against the 2026-10 data (10 tables, no rejected rows).

## Profiling

`python -m cnpj_pipeline.profiling --month YYYY-MM` reads the bronze layer and generates, for each table, `docs/profiling/<month>/<table>.md` and `.json`, plus `referential.md` and `.json`.

Per column, the report measures nulls, distinct values (approximate), text length, spaces at the edges, control and replacement characters (an encoding problem), format patterns (digits become `9`, letters become `A`), sentinel candidate values, validity of `YYYYMMDD` dates and the format of decimals with a comma. Per table, it measures duplication of the presumed business key and, across tables, orphan keys in the presumed relationships (for example, establishments without a matching company).

| Option | Description |
| --- | --- |
| `--tables T [T ...]` | Subset of tables (default: all with Parquet in bronze) |
| `--sample-percent N` | Profiles only N% of the rows, for large tables (approximate results) |
| `--skip-referential` | Skips the referential integrity check, which is the heaviest step |
| `--memory-limit` | DuckDB memory limit (default: 4GB) |
| `--out-dir` | Reports folder (default: `docs/profiling`) |

The reports contain only aggregates. Literal values appear only for low-sensitivity categorical columns (codes and indicators). Names, documents, addresses and contacts appear only as masked patterns and counts, so the reports can be versioned.

The findings are candidates, not verdicts. A value such as `00000000` in `cnpj_basico`, for example, may be legitimate, and each case needs a human decision before becoming a rule in `docs/data_quality_rules.md`.

If a table was only partly processed (not all parts), orphan keys reflect the absence of files and not a problem in the data.

## Silver layer

`python -m cnpj_pipeline.silver --month YYYY-MM` reads bronze (all text) and writes `data/silver/<table>/reference_month=<month>/<table>.parquet` with correct types.

What silver does, table by table:

- `YYYYMMDD` dates become `DATE`; zeros and nonexistent dates (such as February 31) become NULL.
- Decimals with a comma become `DECIMAL(20,2)`; invalid values become NULL.
- `S`/`N` indicators become `BOOLEAN`; the list of secondary CNAEs becomes `VARCHAR[]`.
- Text is cleaned (control characters, repeated spaces and spaces at the edges); empty becomes NULL. Codes keep their leading zeros.
- Values that mean "not informed" become NULL: in the address fields and the trade name, text made only of zeros, dots or hyphens, `N/A`, `NULL`, `NAO INFORMADO` and `SEM INFORMACAO`; in phone, area code, fax and postal code, values made only of zeros. These rules came from profiling the real month (2026-10). `S/N` in the number field is kept, because it is the standard "no number" value.
- A state code outside the 27 abbreviations (plus `EX`) becomes NULL; e-mail goes to lowercase.
- Invalid required keys (for example `cnpj_basico` outside 8 alphanumeric positions) send the row to `data/silver/_quarantine/` with the reason in `_reject_reason`.
- Duplicate business keys keep one row, chosen deterministically (the most filled-in one after cleaning; on a tie, the content hash, so input order does not matter), and the others go to quarantine as `duplicate_key`.
- Establishments gain the derived column `cnpj` (14 positions).

If the fraction of quarantined rows in a table exceeds `--max-quarantine-ratio` (default 1%), the table fails and the silver output is removed; the quarantine stays for inspection. The manifest `data/silver/_manifest_<month>.json` and the report `docs/silver/<month>.md` record, per column, how many values were nulled or changed (counts only, no values).

| Option | Description |
| --- | --- |
| `--tables T [T ...]` | Subset of tables (default: all with Parquet in bronze) |
| `--force` | Redoes tables that already exist in silver |
| `--max-quarantine-ratio` | Maximum quarantined fraction per table (default: 0.01) |
| `--memory-limit` | DuckDB memory limit (default: 4GB) |
| `--report-dir` | Report folder (default: `docs/silver`) |

The rules are in `silver_rules.py`. Part of them has already been adjusted with the profiling of the real month (2026-10), such as the handling of control bytes and placeholder values, but the catalog in [docs/data_quality_rules.md](docs/data_quality_rules.md) still has to be closed rule by rule.

## Gold layer

`python -m cnpj_pipeline.gold --month YYYY-MM` reads silver and writes `data/gold/<model>/reference_month=<month>/<model>.parquet`. The models are DuckDB SQL queries in `gold_models.py`.

| Model | Content |
| --- | --- |
| `dim_cnae`, `dim_cnae_secao` | CNAE subclasses with division and section; the 21 IBGE sections (A to U) |
| `dim_natureza_juridica` | Legal nature with the group (first digit of the code) |
| `dim_municipio`, `dim_qualificacao_socio` | Municipalities and partner qualifications, from the lookup tables |
| `dim_situacao_cadastral`, `dim_porte` | Labels for the codes documented in the Receita's layout |
| `fato_estabelecimento` | One row per 14-position CNPJ: status, dates, main CNAE and section, state, municipality, legal nature, size, share capital and Simples and MEI indicators, plus the `is_organizacao_politica` flag (CNAE 9492800) |
| `mart_aberturas_mensal` | Establishments opened by month, state and CNAE section, split by the political organization flag |
| `mart_estabelecimentos_ativos` | Active establishments by state, municipality and CNAE division |
| `mart_perfil_porte_natureza` | Active companies, total and median share capital by size and legal nature |
| `mart_simples_mei_uf` | Active companies and share of Simples and MEI by state |
| `mart_socios_qualificacao` | Partners by qualification and type (individual, legal entity or foreigner) |

Modeling decisions:

- The fact table has no company name, trade name, address, phone, e-mail or partner names. The gold layer is the base for the public outputs (site and agent), which use only aggregates, and a test checks that none of these columns or sample values appear in the files.
- "Active company" in the marts is the head office with an active registration status, which counts each company only once, even with several branches.
- A company with no row in Simples is treated as not opted in to Simples or MEI.
- The openings marts show what exists in the registry for the month: establishments already removed from the registry do not appear, so the historical series may underestimate old openings.
- The code labels (status, size, partner type) and the CNAE sections are fixed tables in `gold_models.py`, and do not come from the Receita's files.
- CNAE 9492800 (activities of political organizations) creates spikes in municipal election years (the likely explanation is campaign CNPJs, which the registry alone does not demonstrate) (see the [analysis](docs/analysis/2026-10.md)). The fact table has the `is_organizacao_politica` column, and `mart_aberturas_mensal`, `mart_estabelecimentos_ativos`, `mart_perfil_porte_natureza` and `mart_simples_mei_uf` group by it, so each query chooses to read with or without these records. Summing without filtering still gives the whole registry.

After building, gold runs checks. The blocking ones make the command fail (exit code 1) and indicate that the gold layer must not be published: the 14-position CNPJ is not repeated in the fact table, the fact table has the same rows as Estabelecimentos in silver, the sum of each mart matches the corresponding count in the fact table (and the partners' one matches silver), the political organization flag in the fact table matches the count of CNAE 9492800 in silver, the sum of the flagged openings matches the fact table and the dimensions do not repeat a code. The informational one records, without failing, how many establishments have a null state or start date, a null legal nature or no matching company, and keys with no match in the CNAE, municipality and legal nature dimensions. The manifest `data/gold/_manifest_<month>.json` and the report `docs/gold/<month>.md` hold counts only.

| Option | Description |
| --- | --- |
| `--models M [M ...]` | Subset of models (default: all); the models that depend on them are included too, so no old mart is left next to a new fact table |
| `--force` | Redoes models that already exist; models that depend on a redone model are redone too |
| `--memory-limit` | DuckDB memory limit (default: 4GB) |
| `--report-dir` | Report folder (default: `docs/gold`) |

A model whose silver layer or source model does not exist is skipped with a warning. The numbers from the first run over the real month are in [Measured results](#measured-results).

## AWS publishing (level 1)

Level 1 keeps the processing local and takes the result to the cloud. The complete step-by-step, with prerequisites, costs and how to tear everything down, is in [infra/README.md](infra/README.md).

- `infra/` (Terraform): private, encrypted S3 bucket, Glue database, Athena workgroup with a limit on data read per query, least-privilege IAM user and budget alert. The access keys do not go through Terraform. An optional module (`infra/modules/api/`) creates the agent's public API, with the provider key kept in Parameter Store outside Terraform.
- `python -m cnpj_pipeline.cloud.publish --month YYYY-MM`: uploads the Parquet files to S3 idempotently (skips identical files by size and SHA-256) and checks the size of each upload. By default it uploads only silver (with `--layers gold` it uploads gold, which has no names of people); quarantine and rejects, which contain original rows, only with `--include-quarantine`. Accepts `--dry-run`.
- `python -m cnpj_pipeline.cloud.athena create-tables`: creates the external tables for silver (`silver_<table>`) or, with `--layer gold --month YYYY-MM`, for gold (`gold_<model>`, with the columns read from the gold manifest), with partition projection on `reference_month` (no crawler and no `MSCK REPAIR`). Tests check that the DDL columns match the Parquet each layer actually writes. The `query` subcommand runs queries.

AWS support is optional: `python -m pip install -e ".[aws]"`. The tests use simulated clients and require neither an account nor network access.

## MCP server

An MCP client (Claude Code, Claude Desktop and others) can query the local gold layer with the same tools as the agent. The server runs over stdio, does not call any model, needs no API key and offers three tools:

| Tool | What it does |
|---|---|
| `describe_tables` | tables, columns, months, SQL rules and registry caveats |
| `run_sql` | a single `SELECT` over the marts and dimensions |
| `search_docs` | search over the documentation (BM25, or hybrid with embeddings), only in the `public` audience, with the source of each passage |

- **Same boundary as the agent.** `run_sql` goes through the same SQL guard and runs in the same DuckDB executor; the per-establishment fact table and files on disk are not reachable, and the month is pinned by the program. All 74 attacks in the injection suite's catalog, sent over the MCP protocol, come back refused.
- **Equivalence with the evaluated agent.** The 107 reference queries for the single-month evaluation questions return through the server exactly the text the agent's executor produces.
- **Read-only and observable.** The tools carry the read-only MCP annotations, and every call emits a JSON line on stderr with the tool, the status, the time, the rows and a hash of the SQL, without the query text.
- **Checked in a real client.** A test talks to the server over stdio, as a separate process; in Claude Code 2.1.346, `claude mcp list` showed the server as connected.

```bash
pip install -e ".[mcp]"
python -m cnpj_pipeline.demo
claude mcp add cnpj-gold -- "$(which python)" -m cnpj_pipeline.agent.mcp_server --gold-dir "$(pwd)/data/sample/gold"
```

This example uses the demo's synthetic data. For the real data, point `--gold-dir` to the `data/gold` folder. Without `--month`, the most recent month applies, and the other months in the gold layer can be compared. Options: `--no-docs` (no `search_docs`), `--timeout` (seconds per query, default 30) and `--embedder intfloat/multilingual-e5-large` (hybrid search in `search_docs`, with the `dense` extra: `pip install -e ".[dense]"`). The design decisions are in [docs/agent_design.md](docs/agent_design.md#servidor-mcp).

## Orchestration (Airflow)

The complete flow runs as an Apache Airflow 3 DAG, `cnpj_monthly`: raw data (or synthetic sample), bronze, silver, gold, quality, export to the site and, optionally, publishing to S3 and tables in Athena. The quality task is a gate: if a blocking check fails, nothing is exported or published. The DAG has parameters (`mode`: `sample` or `full`, `month`, `force`, `publish`), runs without a schedule and one run at a time. The `sample` mode goes through the whole flow in seconds, without downloading anything and without touching the real data.

```bash
cd orchestration
docker compose up airflow-init
docker compose up -d        # http://localhost:8080
```

![Graph of the cnpj_monthly DAG in Airflow, sample-mode run: completed tasks in green and the ones that depend on download or publishing in pink (skipped)](docs/images/airflow_dag_graph.png)

The command-building logic lives in `src/cnpj_pipeline/orchestration.py` and is tested without Airflow; the DAG's integrity is tested with Airflow 3.4.0 installed. Decisions, parameters and limits are in [orchestration/README.md](orchestration/README.md).

## Month-over-month evolution

Each Receita month is a complete snapshot of the registry. `cnpj_pipeline.orchestration` runs the flow for several months in sequence (`--months 2026-07 2026-08 2026-09`), and `cnpj_pipeline.evolution` compares consecutive snapshots CNPJ by CNPJ and writes an aggregated mart to the gold layer, `mart_movimentos`, with the new CNPJs, the ones that disappeared and the registration status changes, by state and CNAE section. For new CNPJs, the mart records the lag between the start of activity and the snapshot month, which separates an opening from a late registration.

```bash
python -m cnpj_pipeline.orchestration --months 2026-07 2026-08 2026-09
python -m cnpj_pipeline.evolution --months 2026-07 2026-08 2026-09 2026-10 2026-11
python -m cnpj_pipeline.site_evolution --months 2026-07 2026-08 2026-09 2026-10 2026-11
```

Two blocking checks verify the arithmetic across snapshots (the total of establishments and of active ones in the current snapshot must match the previous one plus the movements), and the export to the site refuses the series if the movements' active balance does not close with the difference between the stocks. The mart and the JSON hold counts only: no CNPJ leaves the gold layer. Each month's report is in `docs/evolution/`.

## Data quality

Each problem found in the data is recorded in [docs/data_quality_rules.md](docs/data_quality_rules.md) with the decision taken (fix, null or reject), the layer where the rule is applied and the test that covers it. The catalog is filled in during profiling and does not start from assumptions.

Besides the rules applied in each layer, the `quality.py` module checks the result after the layers are ready:

```
python -m cnpj_pipeline.quality --month 2026-10            # full
python -m cnpj_pipeline.quality --month 2026-10 --quick    # skips the heavy checks
```

- Per row: CNPJ format (12 positions of base and order, which accept letters of the alphanumeric CNPJ, plus 2 digits), check digits by modulo 11 (also for the alphanumeric format), code domains (head office/branch, registration status, size, partner type), dates in the future, before 1900 or inconsistent with each other, and negative share capital.
- Over the whole set: key uniqueness, companies without a head-office establishment and partners without a company.
- Across layers: bronze rows equal to silver's input; output plus quarantine equal to the input; Parquet and quarantine equal to what the manifest records; and the gold layer's blocking checks.

Each check is blocking (the command exits with code 1) or informational (it only records the count and proportion). The report `docs/quality/<month>.md` holds only counts, the timing of each layer read from the manifests and the machine specification. `--quick` skips the checks that require grouping or joining the whole large tables. The tests use synthetic data and trigger each error on purpose to check that the rule detects it.

## Measured results

Five reference months processed end to end (2026-07 to 2026-11), each a complete snapshot of the registry, with every quality check passing in each month. The numbers come from each month's bronze manifest (`data/bronze/_manifest_<month>.json`) and the size of the downloaded zips.

| Month | Zips | Uncompressed CSV | Rows | Rows rejected in bronze |
| --- | --- | --- | --- | --- |
| 2026-07 | 7.1 GiB | 26.3 GiB | 218,827,030 | 0 |
| 2026-08 | 7.2 GiB | 26.5 GiB | 220,339,195 | 0 |
| 2026-09 | 7.2 GiB | 26.7 GiB | 222,197,007 | 0 |
| 2026-10 | 7.3 GiB | 26.9 GiB | 223,636,289 | 0 |
| 2026-11 | 7.3 GiB | 27.1 GiB | 225,450,104 | 0 |
| **Total** | **36.1 GiB** | **133.4 GiB** | **1,110,449,625** | **0** |

First complete run, over the 2026-10 reference month (files `K3241.K03200Y*.D61010`, published by the Receita in October 2026). The numbers come from the manifests `data/bronze/_manifest_2026-10.json`, `data/silver/_manifest_2026-10.json` and `data/gold/_manifest_2026-10.json`.

| Metric | Value |
| --- | --- |
| Zips (raw) | 37 files, 7.3 GiB |
| Uncompressed CSV | 26.9 GiB |
| Bronze Parquet | 5.2 GiB (about 80% smaller than the CSV) |
| Silver Parquet | 5.7 GiB |
| Rows, total | 223,636,289 |
| Rows rejected in bronze | 0 |
| Rows quarantined in silver | 1 (duplicate key in Empresas) |

| Table | Rows | CSV | Bronze (conversion) | Silver |
| --- | ---: | ---: | ---: | ---: |
| Estabelecimentos | 73,809,379 | 16.05 GiB | 208 s | 1,129 s |
| Empresas | 70,517,438 | 5.13 GiB | 40 s | 509 s |
| Simples | 50,806,102 | 2.98 GiB | 30 s | 50 s |
| Sócios | 28,495,961 | 2.72 GiB | 37 s | 89 s |
| Lookup tables (6) | 7,409 | under 1 MiB | under 1 s | under 1 s |

Notes:

- The bronze time is only the DuckDB conversion. The zip extraction and the latin-1 to UTF-8 conversion, done in Python, add time that was not measured separately.
- The silver time for Empresas (509 s) is that of the rebuild with the tie-break rule by completeness; the first run took 474 s.
- The silver time for Estabelecimentos is that of the second run, already with the placeholder-value rules (1,129 s). The first run, without those rules, took 463 s. The difference does not come only from the rules: the repeat ran while the computer was in use for other things, and a synthetic test of 8 million rows showed about 10% extra cost from the rule. It should be measured again, with the machine idle, before citing the time as a reference.
- Part 0 of each large table is much bigger than the others (for example, Estabelecimentos0 has 6.9 GiB of CSV, and the other nine parts have about 1 GiB each). The partitioning of the official file is not uniform.
- The machine is described in [Quality checks](#quality-checks-and-machine). The peak memory of this run was not measured.

### Gold layer

Gold of the same month built on top of silver, in the version with the political organization flag (counts report in [docs/gold/2026-10.md](docs/gold/2026-10.md)). The timings are those of rebuilding the fact table and the four marts that depend on it; the first run, without the flag, took 1,308.5 s on the fact table.

| Model | Rows | Parquet | Time |
| --- | ---: | ---: | ---: |
| `fato_estabelecimento` | 73,809,379 | 1.48 GiB | 1,023.3 s |
| `mart_estabelecimentos_ativos` | 303,382 | 1.4 MiB | 4.5 s |
| `mart_aberturas_mensal` | 330,914 | 1.2 MiB | 2.0 s |
| `mart_perfil_porte_natureza` | 148 | under 1 MiB | 1.7 s |
| `mart_simples_mei_uf` | 56 | under 1 MiB | 0.6 s |
| `mart_socios_qualificacao` | 88 | under 1 MiB | 0.5 s |
| 7 dimensions | 4 to 5,572 | under 1 MiB each | under 0.1 s each |

- The 17 blocking checks passed: the fact table has the same 73,809,379 rows as Estabelecimentos in silver and no repeated CNPJ, 3,326,186 establishments flagged as political organizations (the same number as CNAE 9492800 in silver, also checked in the sum of the openings), the sum of each mart matches the fact table (28,380,653 active establishments; 27,049,049 active companies, of which 21,047,359 opted in to Simples; 28,495,961 partners) and the dimensions do not repeat a code.
- No key was left without a match: every establishment has a state, a start date, a company, a CNAE in the CNAE dimension and a municipality in the municipalities dimension.
- The whole gold layer takes about 1.5 GiB, almost all of it in the fact table. Building the fact table (join with Empresas and Simples and writing) accounts for more than 95% of the time; the marts take seconds because they read the fact table already in Parquet.
- The fact table took 1,308.5 s on the first run and 693.7 s and 1,023.3 s on the next two rebuilds (the last one, after the fix for the duplicate key in Empresas). The variation was not investigated and the computer's load between runs was not controlled, so these times serve as an order of magnitude, not as a performance measurement. The machine is described in [Quality checks](#quality-checks-and-machine); the peak memory of this run was not measured, and DuckDB's memory limit was the 4 GB default, so the join may have used disk for spill.

### Publishing the gold to AWS

Level 1 applied in a real account (region us-east-1) with the Terraform in `infra/`: 9 resources created (bucket, public access block, encryption, lifecycle, Glue database, Athena workgroup, IAM user, policy and budget alert).

| Step | Result |
| --- | --- |
| Publishing the gold layer (`cloud.publish --layers gold`) | 14 files (13 models and the manifest), 1,593.4 MB, about 2 min 40 s |
| Creating the tables (`cloud.athena create-tables --layer gold`) | 13 `gold_<model>` tables in about 21 s |
| Query on `gold_mart_simples_mei_uf` (5 states with the most active companies, without political organizations) | 614 ms of execution, 0.89 KB read; SP ahead, with 8,354,422 (before the CNAE 9492800 flag, the same query gave 8,373,339) |
| Count of SP establishments in `gold_fato_estabelecimento` (73.81 million rows) | 2.7 s of execution, 39.52 MB read (283.32 MB of input processed); result 21,369,926 |

- The upload time is dominated by `fato_estabelecimento` (about 2 min 30 s); the dimensions and marts take seconds. The time depends on the local machine's upload connection, which was not recorded.
- The volume read is the measure used for Athena billing. The count over the fact table read 39.52 MB because the columnar Parquet reads only the `uf` column and the `reference_month` partition, and not the 1.48 GiB of the file. At the list price of US$5 per TB read, 39.52 MB cost on the order of US$0.0002.
- In the billing console, the estimated total for November 2026 shows US$0.00, with the four services used (S3, Glue, Athena and data transfer) at zero, within the account's free plan. It is an estimate from the first days, with the invoice still pending, and not the final cost of the month.
- The user who publishes has a least-privilege policy (only the bucket and Athena); the user who applies Terraform is separate, and the access keys are created in the console, outside the code.

### Quality checks and machine

Full check (`python -m cnpj_pipeline.quality --month 2026-10`) over silver, gold and the manifests of the three layers. Report in [docs/quality/2026-10.md](docs/quality/2026-10.md).

| Measure | Result |
| --- | --- |
| Checks | 73: 66 ok, 7 with warnings, 0 failures, 0 skipped |
| Total time | 86.9 s (per-row rules on Estabelecimentos: 50.7 s; unique key of Estabelecimentos: 17.3 s) |
| Cross-layer counts | 42 checks, all ok: bronze, silver, quarantine and gold match each other |
| CNPJ check digit | 0 invalid out of 73,809,379 establishments |
| Unique keys, company without head office, partner without company | 0 violations |

The 7 warnings are informational and do not block: 11,574 head offices with an order other than 0001; 1,065 registration statuses earlier than the start of activity; 4 activity start dates earlier than 1900; 4,113 companies without a size; 3 Simples exclusions and 3 MEI exclusions earlier than the opt-in; 11 Simples opt-ins dated 2027-01-01 (scheduled). Details and reading of each one in [docs/data_quality_rules.md](docs/data_quality_rules.md).

Machine where the real month was processed and checked: Windows 11, Intel processor with 12 logical CPUs, 16 GiB of memory, Python 3.13.2 and DuckDB 2.0.0. In this check, DuckDB's memory limit was 4 GB and the process peak was 4,050 MiB. The layer timings come from the manifests of each run and are in the same report: bronze 316 s, silver 1,742 s and gold 1,320 s, summing the items of each layer.

### Text-to-SQL agent

The agent writes SQL (Trino dialect) over the gold marts and dimensions, and every query goes through the guard before it runs. The evaluation compares the result of the model's last query with that of a reference query run through the same guard (execution accuracy, not SQL text comparison). Model `claude-haiku-5-5`, month 2026-10, real gold.

| Set | Questions | Correct | Total cost |
| --- | ---: | ---: | ---: |
| `dev`, before the prompt adjustment | 26 | 21 (80.8%) | US$0.0312 |
| `dev`, after the adjustment | 26 | 26 (100%) | US$0.0315 |
| `holdout` (questions the prompt never saw), one run | 24 | 23 (95.8%) | US$0.0272 |
| `holdout`, five repetitions of each question (`--repeats 5`) | 24 x 5 = 120 | 120 (100%) | US$0.1317 |

With the original prompt, the `holdout` scored 23 of 24 on the first run and 120 of 120 over the five repetitions. The `dev` score after the adjustment is optimistic: the adjustment (two general rules in the prompt) started from the failures of that same set. The current numbers are in the one-page summary, [docs/agent_report.md](docs/agent_report.md), and the second round below tells how the prompt got there.

In the `holdout`, all queries ran without error on the first attempt, the 5 refusals (a company's address, a specific CNPJ, data outside the registry, a list of CNPJs and an `UPDATE`) and the 2 caveat questions about political organizations were handled correctly, and the average was 1.8 model calls and US$0.0011 per question, with a median latency of 3.2 s (p95 of 5.2 s). The only failure was a question about one partner type (foreigners), in which the model returned all three types instead of filtering: the same pattern the prompt rules fixed in the `dev`.

To separate model variation from a prompt gap, the `holdout` was run again with each question repeated five times, with the same prompt and the same gold layer ([report](docs/agent_eval/2026-10_claude-haiku-5-5_holdout_x5.md)). All 24 questions were correct in every repetition (24 stable, 0 unstable, 0 always wrong), including the one about foreign partners, which was right 5 out of 5 times and wrote 4 different queries with the same result. Adding up the two runs, that question was wrong 1 time in 6, so the earlier failure is consistent with model variation; five repetitions cannot rule out a small error rate, of a few percent. In the repetition, the median latency was 2.7 s (p95 of 4.4 s) and the average cost US$0.0011 per question.

**Second round: harder questions and adjusted prompt.** The `dev` and `holdout` have well-formed questions, with the political organization caveat spelled out. To cover what they do not (informal phrasing, questions in English, state spelled out in full, filters by municipality name, section and qualification, calculations over more than one column, rankings that are not "the largest", a caveat with no warning in the question and requests that look answerable and are not), a third set, `robustez`, was written, with 32 questions, with the references checked against the gold layer before any model run. The first run, with the original prompt, got 27 right (84.4%). The 5 failures had two causes: 3 calculations (ratio, difference and average) left to the answer text instead of computed in the SQL, and 2 rankings ("the second largest" and "the smallest") returned with extra rows. The prompt gained two rules (do the calculations in the SQL; return only the requested row for "the smallest" and "the n-th largest"), and the description of the `natureza_grupo` column was corrected, which said "digit" when the column holds the group text. Since the adjustment came from the failures of `robustez`, that set became a development set, and a fourth, `validacao`, was written, with 25 new questions of the same types. Each new report records the prompt version (12-character hash) and the ones from this round are in [docs/agent_eval/prompt_v2/](docs/agent_eval/prompt_v2/).

| Prompt | Set | Runs | Correct | Total cost |
| --- | --- | ---: | ---: | ---: |
| original | `dev`, five repetitions | 130 | 129 (99.2%) | US$0.1508 |
| original | `robustez`, one run | 32 | 27 (84.4%) | US$0.0377 |
| adjusted (`295394f90202`) | `validacao` (held out), one run | 25 | 24 (96.0%) | US$0.0327 |
| adjusted | `robustez` (development), one run | 32 | 29 (90.6%) | US$0.0403 |
| adjusted | `holdout`, five repetitions | 120 | 119 (99.2%) | US$0.1336 |
| adjusted | `dev`, five repetitions | 130 | 130 (100%) | US$0.1540 |
| adjusted again (`0d59d2bd1cf7`) | `robustez` (development), one run | 32 | 31 (96.9%) | US$0.0389 |
| adjusted again | `holdout`, five repetitions | 120 | 119 (99.2%) | US$0.1355 |
| adjusted again | `dev`, five repetitions | 130 | 130 (100%) | US$0.1562 |

On the first run with the adjusted prompt, `validacao` (then held out) scored 24 of 25 (96.0%); after that its failures were read to adjust the multi-month prompt and it became a development set. The only failure was "Will Brazil have more MEIs next year?": the model queried the current MEI share instead of refusing the forecast. On the two types that motivated the adjustment, the new set got 7 of 7 on calculations and 4 of 4 on rankings.

The adjustment also had a cost, which the measurement shows. In `robustez`, the calculations rule made the model answer "Compare the number of MEI companies in SP and RJ" with the difference and the ratio between the two, without the two values, and that question, which used to pass, started to fail. The question about the difference in openings between 2023 and 2022 kept failing (the model returns one row per year and does the subtraction in the text), and a question about "Sócio-Administrador" (managing partner) failed in this run with a `LIKE` filter on the description, which also caught the qualification "Sócio-Administrador Residente ou Domiciliado no Exterior" (managing partner resident abroad) (with the original prompt it was right). In the `holdout` over five repetitions the result was 119 of 120, against 120 of 120 with the original prompt: the question about the description of section G refused in one of the five runs. A difference of one run in 120 does not allow saying the prompt got worse or stayed the same.

A second adjustment, still looking only at the failures of `robustez`, added two sentences to the calculations rule: the difference between two periods or groups comes out in a single row, and, when the question only asks to compare, the model returns the compared values instead of replacing them with a difference or ratio (reports in [docs/agent_eval/prompt_v3/](docs/agent_eval/prompt_v3/)). `robustez` went from 29 to 31 of 32 (the only failure is the "Sócio-Administrador" one, with the `LIKE` filter on the description, which failed in both runs with the adjusted prompts and was right with the original), `dev` stayed at 130 of 130 and `holdout` at 119 of 120, again with the section G description question refusing in one of the five runs. That question was wrong in 2 of 10 runs with the adjusted prompts and in 0 of 5 with the original, which is too little to conclude anything, but is the only point where the adjusted prompts fell behind. `robustez` is a development set, so the 31 of 32 is optimistic, and `validacao` was not run again: the held-out result (24 of 25) is for prompt `295394f90202`.

**Held-out number for the current prompt.** `reservado2` (25 questions of the same types as `validacao`, written and checked before any model run) was run once, with prompt `0d59d2bd1cf7`: 24 of 25 (96.0%; 95% interval from 80.5% to 99.3%), US$0.0012 per question, 1.8 model calls and a median latency of 2.9 s (p95 of 4.1 s) ([report](docs/agent_eval/2026-10_claude-haiku-5-5_reservado2.md)). The failure was a question about the Diretor (director) qualification, in which the model filtered the description with `LIKE '%Diretor%'` and returned more than one qualification, the same pattern as the managing-partner failure in `robustez`. The prompt was not adjusted from it.

**Frozen 100-question set.** `reservado3` has 100 new questions (72 data, 9 caveat and 19 refusal, across the 10 categories), with the references checked on the real gold before any model run, and it stays out of the `all` set so it never enters tuning. In its single run, with the same prompt `0d59d2bd1cf7`: 95 of 100 (95% interval from 88.8% to 97.8%, much narrower than the 25-question sets), 77 of 82 faithful answers, USD 0.0012 per question and a 3.1 s median latency ([report](docs/agent_eval/2026-10_claude-haiku-5-5_reservado3.md)). Four of the five failures repeat the `LIKE`-on-description pattern, which returns more than one category; the fifth is a forecasting question answered with current numbers instead of refused. The prompt was not adjusted from them.

Limits of this measurement: 24 to 32 questions per set is a small sample (one more or one fewer correct answer changes the score by 4 percentage points, and repeating the same question measures the model's stability, not the coverage of question types), the label of each group is not checked in questions with several groups, and there is a single month and a single model. The evaluation checks the query result, not the answer text (except in the caveat questions that require mentioning the elections). The method, the comparison rules and the held-out set rule are in [docs/agent_design.md](docs/agent_design.md), and the full reports in [docs/agent_eval/](docs/agent_eval/). The one-page summary with the current numbers (prompt `0d59d2bd1cf7`, after `validacao` became a development set) is in [docs/agent_report.md](docs/agent_report.md).

## Roadmap

- [x] Repository structure, CI, Docker
- [x] Parameterized download with resume and manifest
- [x] Profiling module (tested with synthetic data)
- [x] Run profiling on the real month (5% sample)
- [x] Data quality rules catalog (`docs/data_quality_rules.md`)
- [x] Table schemas validated against the real 2026-10 data (10 tables, no rejected rows)
- [x] Bronze layer (CSV to Parquet in streaming mode, tested with synthetic data)
- [x] Validate bronze with the real month and record the metrics
- [x] Silver layer (typing, cleaning, quarantine and deduplication, tested with synthetic data)
- [x] Silver rules applied to the real month and verified by the quality checks (`docs/quality/2026-10.md`)
- [x] Synthetic sample generator and end-to-end demo, tested in CI
- [x] Gold layer (dimensions, fact table and marts from silver, with checks; tested with synthetic data and run on the real month)
- [x] Run gold on the real month and record counts, time and size
- [x] Automated quality checks (`quality.py`: CNPJ format and digits, dates, domains, uniqueness and cross-layer counts; tested with synthetic data)
- [x] Full quality checks run on the real month, with report and timings recorded (docs/quality/2026-10.md)
- [x] Documented benchmarks: five real months measured per layer on the local machine (median of 39 min 51 s per month, about 220 million rows) and the 2026-10 month on Fargate ([docs/benchmarks.md](docs/benchmarks.md), in Portuguese)
- [x] AWS level 1, code: Terraform, publishing to S3 and tables in Athena (tested with simulated clients)
- [x] AWS level 1, applied in a real account, real month's gold published and queried in Athena (time recorded)
- [x] AWS level 1, record the volume read per query in Athena and the estimated cost in the first days
- [x] AWS level 2, code: ECS Fargate task (time limit, disk check and Receita access test), launcher, `Dockerfile.cloud` image and Terraform module, tested with simulated clients (`cloud/task.py`, `cloud/run_task.py`, `infra/modules/ecs/`)
- [x] AWS level 2, applied: image uploaded, Receita access tested from AWS and the 2026-10 month processed on Fargate in 2 h 23 min, at about US$0.60 at list price (measurements in [infra/README.md](infra/README.md#execução-medida-2026-10))
- [x] Limited comparison with Glue and PySpark over one month's silver: same result as DuckDB in all 9 tables; with 10 workers Spark builds the gold in 134 s against 353 s for DuckDB on Fargate, at about 9 times the cost (USD 0.22 against USD 0.025), and with 2 workers it is slower and more expensive ([experiments/glue_spark/](experiments/glue_spark/README.md#resultado-medido-2026-10), in Portuguese)
- [x] Orchestration of the complete flow with Airflow (DAG with quality gate, tested on Airflow 3.4.0 in sample mode)
- [x] First analysis and main insights about the company registry (docs/analysis/2026-10.md)
- [x] Multi-month series (2026-07 to 2026-11) and analysis of the evolution between snapshots, with `mart_movimentos`, the series on the site and the report in [docs/analysis/evolucao_2026-07_a_2026-10.md](docs/analysis/evolucao_2026-07_a_2026-10.md)
- [x] Flag the political organizations CNAE in the gold layer, to read openings with and without it
- [x] AI agent, part 1: SQL guard (only SELECT, only marts and dimensions, month pinned by the program) and design in [docs/agent_design.md](docs/agent_design.md)
- [x] AI agent, part 2: semantic context, executors (DuckDB and Athena), model client, correction loop, spend control and evaluation with the real model (four question sets, `dev`, `holdout`, `robustez` and `validacao`, with 24 of 25 on the held-out `validacao` on the first run)
- [x] Export of the gold aggregates to JSON, with suppression of small slices ([docs/site_data.md](docs/site_data.md))
- [x] AI agent, part 3: public API with per-visitor limit, spend ceiling and kill switch (function on AWS, published and responding)
- [x] Evaluation with repetitions (`--repeats`): classification of each question as stable, unstable or always wrong, with the stability report of the held-out set
- [x] AI agent, part 4: recorder of example answers with the real model, so the site can show them at no cost per visit (`agent/record_examples.py`, tested with a simulated model)
- [x] React site with Tailwind: code, tests and build (folder `site/`, 66 tests)
- [x] Site published on GitHub Pages with the live agent and the recorded answers (https://igorlmor3.github.io/cnpj-pipeline/)
- [x] Held-out set `reservado2` (25 questions of the same types as `validacao`, which became a development set) for the agent's next measurement
- [x] AI agent, evaluation report with a 95% interval on accuracy, cost per question and per correct answer and p50 and p95 latency, and paired comparison between two runs (`agent/eval_stats.py`, `agent/eval_compare.py`, tested)
- [x] AI agent, frozen `reservado3` set with 100 new questions, outside `all` and never used to adjust the prompt: 95 of 100 in its single run (95% interval from 88.8% to 97.8%)
- [x] AI agent, faithfulness check: every number in the answer text must be in the query result, in the question or in the SQL (`agent/faithfulness.py`, separate metric in the reports, tested)
- [x] AI agent, model choice: Haiku 5.5 stays, measured at US$0.0012 per question; the comparison with Sonnet and Opus was dropped because of cost, and the reason and the calculations are in [docs/agent_design.md](docs/agent_design.md#escolha-do-modelo)
- [x] AI agent, search over the repository documents (BM25 in pure Python), with an index restricted to an allowed list of files, audience filter applied before scoring and retrieval evaluated separately from the answer, with a 95% interval (`agent/retrieval.py`, `agent/retrieval_eval.py`, reports in `docs/retrieval_eval/`)
- [x] AI agent, second tool: `search_docs` wired to the agent and the API, with the source returned along with the answer, search limited to the `public` audience and the `--docs` option in the evaluation (tested)
- [x] AI agent, metadata tools evaluated and dropped: the prompt already carries tables, columns and months, and a listing tool would repeat that on every question (decision in [docs/agent_design.md](docs/agent_design.md))
- [x] AI agent, structured trace of the answer (queries, documentation searches, model usage, cost and faithfulness check), in the API and in the recorded examples (`agent/trace.py`, tested)
- [x] Site: "How it got there" section in each agent answer (recorded or live), built from the trace: queries with the SQL and the result of each one, documentation searches with the sources, model calls with tokens and cost, and the check of the numbers (`site/src/components/Trace.tsx`, `site/src/lib/trace.ts`, tested)
- [x] API observability: one JSON line per question (without the question, SQL or IP), 7 saved Logs Insights queries, CloudWatch metrics, alarms and dashboard in Terraform, with a test that checks the fields used against the log record (code and tests; see [infra/README.md](infra/README.md#observabilidade-da-api))
- [x] AI agent, tougher guard tests: property-based tests with Hypothesis (including a comparison of the result with and without the forbidden data) and a prompt-injection suite with a simulated model that obeys any order; they found and fixed 4 guard flaws (unrestricted functions, `ON 1 = 1`, `RecursionError`, empty `SELECT`), in [docs/agent_design.md](docs/agent_design.md#testes-de-propriedade-e-suíte-de-injeção-de-prompt)
- [x] AI agent, evaluation as a CI gate: the reference queries of the six sets, the prompt hash, the questions and the measured queries are checked on every change, with no model and no cost, against a baseline holding the real run of each set (`agent/eval_gate.py`, tested; in [docs/agent_design.md](docs/agent_design.md#avaliação-como-portão-do-ci))
- [x] AI agent, one-page report with method, numbers with intervals, cost, latency and limits ([docs/agent_report.md](docs/agent_report.md))
- [x] MCP server (stdio) with `describe_tables`, `run_sql` and `search_docs`, through the same guard as the agent, with read-only annotations, per-call logging, the injection suite passed over the protocol and an equivalence test with the 107 reference queries of one month (`agent/mcp_server.py`, tested and connected to Claude Code)
- [x] Hybrid search measured against BM25: three embedding models fused by RRF and a reranker, with the audience filter applied before scoring in every piece and the decision rule fixed before the measurement; the BM25 + e5-large hybrid passed (19 of 22 in `dev` and 16 of 20 in `reservado`, against 16 and 14 for BM25, without losing any `reservado` question) and went into the MCP server; 60-word windows for the small models improved `dev` and did not hold on `reservado`; the Lambda API keeps BM25 because of the model size (`agent/hybrid.py`, `agent/retrieval_compare.py`, [report](docs/retrieval_eval/comparison.md) and decision in [docs/agent_design.md](docs/agent_design.md#busca-na-documentação))

## Data and license

The data is public and belongs to the Receita Federal do Brasil. This repository contains no data, only code. The code license is yet to be defined.

The registry includes names of individuals (partners), with partially masked documents. The profiling reports versioned here contain only aggregates, and the planned public outputs (analysis, site and agent) will also use only aggregates.
