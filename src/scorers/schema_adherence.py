"""
Scorer de Aderência ao Schema (Schema Adherence):
Verifica se o SQL gerado pelo LLM usa APENAS colunas e tabelas
que existem no schema real do BigQuery.

Protege contra alucinações de colunas inexistentes.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field


@dataclass
class SchemaAdherenceResult:
    score: float            # 0.0 a 1.0
    aprovado: bool
    colunas_detectadas: list[str]
    colunas_invalidas: list[str]
    tabelas_detectadas: list[str]
    tabelas_invalidas: list[str]
    justificativa: str


# Schema simplificado do Lakehouse para validação
SCHEMA_VALIDO = {
    "fato_pedido": {
        "id_pedido", "id_filial", "id_cliente", "id_produto", "id_vendedor",
        "dt_pedido", "vl_pedido", "qt_pedido", "sk_data",
    },
    "fato_faturamento": {
        "chave_nfe", "id_filial", "id_cliente", "vl_total",
        "dt_emissao", "tp_cfop", "sk_data",
    },
    "dim_filial": {
        "id_filial", "nm_filial", "nm_investida", "sg_estado", "nm_cidade", "fl_ativa",
    },
    "dim_cliente": {
        "id_cliente", "nm_cliente", "tp_documento", "sg_estado", "nm_cidade", "id_filial",
    },
    "dim_produto": {
        "id_produto", "nm_produto", "nm_categoria", "nm_marca", "vl_preco_sugerido",
    },
    "dim_vendedor": {
        "id_vendedor", "nm_vendedor", "nm_cargo",
    },
}

# Todas as colunas válidas (union de todos os schemas)
TODAS_COLUNAS_VALIDAS: set[str] = set().union(*SCHEMA_VALIDO.values())
TODAS_TABELAS_VALIDAS: set[str] = set(SCHEMA_VALIDO.keys())

# Funções SQL que não são colunas
FUNCOES_SQL = {
    "select", "from", "where", "group", "by", "order", "having", "join",
    "left", "right", "inner", "outer", "on", "as", "and", "or", "not",
    "in", "between", "like", "is", "null", "true", "false", "case", "when",
    "then", "else", "end", "sum", "count", "avg", "min", "max", "round",
    "date", "current_date", "interval", "day", "month", "year", "extract",
    "coalesce", "ifnull", "if", "cast", "safe_cast", "date_sub", "date_add",
    "format_date", "parse_date", "timestamp", "distinct", "limit", "offset",
    "with", "union", "all", "except", "intersect", "over", "partition",
    "rank", "row_number", "dense_rank", "lag", "lead", "ntile",
    "asc", "desc", "into", "values", "insert", "update", "delete",
    "create", "table", "view", "replace",
}


def _extrair_identificadores_sql(sql: str) -> tuple[set[str], set[str]]:
    """
    Extrai identificadores do SQL: tabelas (após FROM/JOIN) e colunas (outros).
    Heurística simples — funciona para GoogleSQL padrão.
    """
    # Remove strings literais e comentários
    sql_limpo = re.sub(r"'[^']*'", "''", sql)
    sql_limpo = re.sub(r"--[^\n]*", "", sql_limpo)
    sql_limpo = re.sub(r"/\*.*?\*/", "", sql_limpo, flags=re.DOTALL)

    # Detecta tabelas (após FROM, JOIN, UPDATE)
    tabelas = set()
    for m in re.finditer(
        r"\b(?:FROM|JOIN|UPDATE|INTO)\s+`?[\w.]*?`?\.?`?(\w+)`?\b",
        sql_limpo, re.IGNORECASE
    ):
        tabelas.add(m.group(1).lower())

    # Detecta todos os identificadores word-like
    todos_ids = set(re.findall(r"\b([a-zA-Z_]\w*)\b", sql_limpo))
    
    # Remove funções SQL, tabelas já detectadas e literais numéricos
    colunas = {
        idf.lower() for idf in todos_ids
        if idf.lower() not in FUNCOES_SQL
        and idf.lower() not in tabelas
        and not idf.isdigit()
    }

    return tabelas, colunas


def avaliar_schema_adherence(
    sql: str,
    threshold: float = 0.8
) -> SchemaAdherenceResult:
    """
    Verifica se o SQL usa apenas tabelas e colunas do schema válido.

    Args:
        sql: Query SQL gerada pelo LLM
        threshold: Score mínimo para aprovação

    Returns:
        SchemaAdherenceResult com detalhes de colunas/tabelas inválidas
    """
    tabelas_detectadas, colunas_detectadas = _extrair_identificadores_sql(sql)

    # Valida tabelas
    tabelas_invalidas = [t for t in tabelas_detectadas if t not in TODAS_TABELAS_VALIDAS]

    # Valida colunas (considera contexto das tabelas usadas)
    colunas_validas_no_contexto: set[str] = set()
    for tabela in tabelas_detectadas:
        if tabela in SCHEMA_VALIDO:
            colunas_validas_no_contexto |= SCHEMA_VALIDO[tabela]
    
    # Se não identificou tabelas, usa schema completo
    if not colunas_validas_no_contexto:
        colunas_validas_no_contexto = TODAS_COLUNAS_VALIDAS

    colunas_invalidas = [
        c for c in colunas_detectadas
        if c not in colunas_validas_no_contexto
        and c not in FUNCOES_SQL
        and len(c) > 2  # Ignora aliases curtos como "fp", "df"
    ]

    total_verificados = len(tabelas_detectadas) + len(colunas_detectadas)
    total_invalidos = len(tabelas_invalidas) + len(colunas_invalidas)

    score = max(0.0, 1.0 - (total_invalidos / max(total_verificados, 1)))
    aprovado = score >= threshold

    justificativa = (
        f"Tabelas: {len(tabelas_detectadas) - len(tabelas_invalidas)}/{len(tabelas_detectadas)} válidas. "
        f"Colunas suspeitas: {len(colunas_invalidas)}. "
        f"Score: {score:.2f} ({'PASSOU' if aprovado else 'REPROVADO'})."
    )

    return SchemaAdherenceResult(
        score=round(score, 4),
        aprovado=aprovado,
        colunas_detectadas=sorted(colunas_detectadas),
        colunas_invalidas=sorted(colunas_invalidas),
        tabelas_detectadas=sorted(tabelas_detectadas),
        tabelas_invalidas=sorted(tabelas_invalidas),
        justificativa=justificativa,
    )
