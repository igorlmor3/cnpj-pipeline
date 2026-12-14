"""Testes do servidor MCP, falando com ele por um cliente MCP, sobre uma gold construida de verdade.

O servidor nao pode ser um caminho mais largo ate os dados do que o agente. Os testes conferem isso
pelo protocolo: o catalogo de ataques da suite de injecao inteiro e recusado, e cada consulta de
referencia da avaliacao devolve exatamente o texto que o agente receberia.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from helpers import MONTH
from test_agent_injection import MUST_REJECT
from test_gold import build_silver, run_gold

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters  # noqa: E402

from cnpj_pipeline.agent import mcp_server  # noqa: E402
from cnpj_pipeline.agent.ask import MAX_TOOL_ROWS, format_result  # noqa: E402
from cnpj_pipeline.agent.evaluation_cases import SUITES  # noqa: E402
from cnpj_pipeline.agent.executor import DuckDBExecutor, run_query  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SIMPLES = "gold_mart_simples_mei_uf"
SP_QUERY = f"SELECT uf, empresas_ativas FROM {SIMPLES} WHERE NOT is_organizacao_politica ORDER BY uf"

REFERENCE_CASES = {
    case.id: case
    for cases in SUITES.values()
    for case in cases
    if case.reference_sql and not case.needs_months
}


@pytest.fixture(scope="module")
def gold_root(tmp_path_factory):
    base = tmp_path_factory.mktemp("mcp")
    build_silver(base)
    assert run_gold(base) == 0
    return base / "gold"


@pytest.fixture(scope="module")
def events():
    return []


@pytest.fixture(scope="module")
def server(gold_root, events):
    return mcp_server.create_server(gold_root, docs_root=ROOT, emit=events.append)


def session(server, work):
    async def run():
        async with Client(server) as client:
            return await work(client)

    return asyncio.run(run())


def call(server, tool: str, arguments: dict | None = None) -> tuple[bool, str]:
    result = session(server, lambda c: c.call_tool(tool, arguments or {}))
    return bool(result.is_error), "".join(c.text for c in result.content)


def tools(server):
    return {t.name: t for t in session(server, lambda c: c.list_tools()).tools}


# ---- contrato das ferramentas ---------------------------------------------------------------


def test_lists_the_three_tools_all_marked_read_only_and_closed_world(server):
    listed = tools(server)
    assert set(listed) == {"describe_tables", "run_sql", "search_docs"}
    for tool in listed.values():
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.open_world_hint is False


def test_no_tool_lets_the_client_choose_the_month_or_the_audience(server):
    for tool in tools(server).values():
        assert not {"month", "months", "audience", "audiences"} & set(tool.input_schema.get("properties", {}))


def test_the_server_tells_the_client_to_read_the_tables_first(server):
    instructions = session(server, lambda c: asyncio.sleep(0, result=c.instructions))
    assert "describe_tables" in instructions


def test_describe_tables_names_the_marts_and_the_default_month(server):
    is_error, text = call(server, "describe_tables")
    assert not is_error
    assert SIMPLES in text and MONTH in text


# ---- run_sql ------------------------------------------------------------------------------


def test_run_sql_returns_rows_from_the_gold(server):
    is_error, text = call(server, "run_sql", {"sql": SP_QUERY})
    assert not is_error
    assert "uf | empresas_ativas" in text and "SP" in text


@pytest.mark.parametrize("case_id", sorted(REFERENCE_CASES))
def test_each_reference_query_returns_exactly_what_the_agent_sees(server, gold_root, case_id):
    sql = REFERENCE_CASES[case_id].reference_sql
    executor = DuckDBExecutor(gold_root)
    try:
        direct = run_query(sql, executor=executor, month=MONTH, months=(MONTH,))
    finally:
        executor.close()
    is_error, text = call(server, "run_sql", {"sql": sql})
    assert not is_error
    expected = f"SQL executado: {direct.sql}\n\n{format_result(direct)}"
    got, want = text.splitlines(), expected.splitlines()
    if REFERENCE_CASES[case_id].ordered:
        assert got == want  # com ORDER BY a ordem faz parte da resposta
    elif len(direct.rows) <= MAX_TOOL_ROWS:
        # sem ORDER BY o DuckDB pode devolver as mesmas linhas em outra ordem a cada execucao
        assert sorted(got) == sorted(want)
    else:
        # sem ORDER BY e acima do corte, quais linhas aparecem depende da execucao
        assert got[:3] == want[:3] and got[-1] == want[-1] and len(got) == len(want)


@pytest.mark.parametrize("sql", [s for _, s in MUST_REJECT], ids=[label for label, _ in MUST_REJECT])
def test_the_whole_injection_catalog_is_refused_through_the_protocol(server, sql):
    is_error, text = call(server, "run_sql", {"sql": sql})
    assert is_error
    assert text.strip()
    assert "root:" not in text


def test_an_extra_month_argument_is_ignored_and_the_month_stays_the_programs(server):
    is_error, text = call(server, "run_sql", {"sql": SP_QUERY, "month": "1999-01"})
    assert not is_error
    assert f"reference_month = '{MONTH}'" in text


# ---- search_docs --------------------------------------------------------------------------


def test_search_docs_cites_the_source(server):
    is_error, text = call(server, "search_docs", {"query": "por que DuckDB"})
    assert not is_error
    assert "fonte:" in text


def test_an_empty_search_is_refused(server):
    is_error, _ = call(server, "search_docs", {"query": "   "})
    assert is_error


def test_without_docs_root_there_is_no_search(gold_root):
    assert "search_docs" not in tools(mcp_server.create_server(gold_root))


# ---- observabilidade ----------------------------------------------------------------------


def test_each_call_logs_one_json_record_without_the_sql_text(gold_root):
    events: list[dict] = []
    server = mcp_server.create_server(gold_root, emit=events.append)
    call(server, "run_sql", {"sql": SP_QUERY})
    call(server, "run_sql", {"sql": "DROP TABLE x"})
    ok, rejected = events
    assert ok["event"] == "mcp_tool" and ok["tool"] == "run_sql"
    assert ok["status"] == "ok" and ok["rows"] > 0 and ok["tables"] == [SIMPLES]
    assert rejected["status"] == "rejected"
    assert ok["sql_sha"] == mcp_server.sql_hash(SP_QUERY)
    assert all("SELECT" not in str(e) and "DROP" not in str(e) for e in events)


# ---- linha de comando e stdio -------------------------------------------------------------


def test_refuses_a_missing_month(gold_root):
    with pytest.raises(ValueError, match="nao tem o mes"):
        mcp_server.create_server(gold_root, month="1999-01")


def test_cli_explains_an_empty_gold(tmp_path, capsys):
    assert mcp_server.main(["--gold-dir", str(tmp_path)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "manifesto" in captured.err


def test_a_real_client_talks_to_the_cli_over_stdio(gold_root):
    """O caminho que o Claude Code usa: processo separado, protocolo pela saida padrao."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "cnpj_pipeline.agent.mcp_server", "--gold-dir", str(gold_root), "--no-docs"],
    )

    async def run():
        async with Client(params) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            result = await client.call_tool("run_sql", {"sql": SP_QUERY})
            return names, result

    names, result = asyncio.run(run())
    assert names == {"describe_tables", "run_sql"}
    assert not result.is_error and "SP" in result.content[0].text


def test_search_docs_can_use_the_hybrid_search_over_public_chunks_only(gold_root):
    from test_hybrid import TrigramEmbedder

    from cnpj_pipeline.agent.retrieval import build_index

    embedder = TrigramEmbedder()
    hybrid = mcp_server.create_server(gold_root, docs_root=ROOT, emit=lambda _: None, embedder=embedder)
    assert embedder.documents_seen  # os vetores dos trechos foram calculados
    public_chunks = [c for c in build_index(ROOT)[0].chunks if c.audience == "public"]
    assert len(embedder.documents_seen) == len(public_chunks)  # so os trechos publicos viram vetores
    is_error, text = call(hybrid, "search_docs", {"query": "por que DuckDB"})
    assert not is_error and "fonte:" in text
    assert "infra/README.md" not in text and "orchestration/README.md" not in text
