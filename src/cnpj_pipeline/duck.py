"""Leitura tipada do resultado de uma consulta no DuckDB.

`fetchone()` devolve `None` quando nao ha linha, e o verificador de tipos exige que isso seja tratado
antes de indexar. As consultas deste projeto que usam estas funcoes sao agregacoes sem GROUP BY, que
sempre devolvem exatamente uma linha; se uma delas nao devolver, o erro e explicito em vez de um
`TypeError` solto mais adiante.
"""

from __future__ import annotations

from typing import Any

import duckdb

DuckConfig = dict[str, str | bool | int | float | list[str]]
"""Tipo das opcoes de `duckdb.connect(config=...)`."""


def fetch_row(result: duckdb.DuckDBPyConnection) -> tuple[Any, ...]:
    """Primeira linha do resultado de `con.execute(...)`."""
    row = result.fetchone()
    if row is None:
        raise RuntimeError("a consulta agregada nao devolveu nenhuma linha")
    return row


def fetch_value(result: duckdb.DuckDBPyConnection) -> Any:
    """Primeira coluna da primeira linha do resultado de `con.execute(...)`."""
    return fetch_row(result)[0]
