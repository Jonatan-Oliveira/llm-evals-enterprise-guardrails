"""
Eval Runner: orquestra a execução de um conjunto de testes (suite)
contra os scorers de qualidade de LLM.

Produz um relatório consolidado com scores por dimensão.
"""
from __future__ import annotations
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.scorers.faithfulness import avaliar_fidelidade
from src.scorers.schema_adherence import avaliar_schema_adherence
from src.scorers.hallucination_detector import detectar_alucinacoes


@dataclass
class CasoTeste:
    id: str
    pergunta: str
    contexto: str
    resposta_llm: str
    sql_gerado: str = ""
    resposta_esperada: str = ""
    tags: list[str] = field(default_factory=list)


@dataclass
class ResultadoCaso:
    caso_id: str
    pergunta: str
    score_fidelidade: float
    score_schema: float
    score_alucinacao: float
    score_geral: float
    aprovado: bool
    detalhes: dict[str, Any]
    tempo_ms: float


@dataclass
class RelatorioEval:
    total_casos: int
    casos_aprovados: int
    taxa_aprovacao: float
    score_medio_fidelidade: float
    score_medio_schema: float
    score_medio_alucinacao: float
    score_medio_geral: float
    resultados: list[ResultadoCaso]

    def to_dict(self) -> dict:
        return {
            "resumo": {
                "total_casos": self.total_casos,
                "casos_aprovados": self.casos_aprovados,
                "taxa_aprovacao": f"{self.taxa_aprovacao:.1%}",
                "score_medio_geral": round(self.score_medio_geral, 4),
                "score_fidelidade": round(self.score_medio_fidelidade, 4),
                "score_schema": round(self.score_medio_schema, 4),
                "score_alucinacao": round(self.score_medio_alucinacao, 4),
            },
            "resultados": [
                {
                    "id": r.caso_id,
                    "pergunta": r.pergunta[:80],
                    "score_geral": round(r.score_geral, 4),
                    "aprovado": r.aprovado,
                    "tempo_ms": round(r.tempo_ms, 1),
                }
                for r in self.resultados
            ],
        }


class EvalRunner:
    """
    Executor de suites de avaliação para agentes LLM enterprise.

    Avalia três dimensões:
    - Fidelidade: resposta baseada nos dados recuperados?
    - Aderência ao Schema: SQL usa colunas/tabelas reais?
    - Alucinações: dados inventados?

    Score geral = média ponderada das três dimensões.
    """

    PESOS = {
        "fidelidade": 0.4,
        "schema": 0.35,
        "alucinacao": 0.25,
    }

    def __init__(self, threshold_aprovacao: float = 0.70):
        self.threshold = threshold_aprovacao

    def avaliar_caso(self, caso: CasoTeste) -> ResultadoCaso:
        """Executa todos os scorers em um único caso de teste."""
        inicio = time.time()

        # Scorer 1: Fidelidade
        r_fidelidade = avaliar_fidelidade(caso.resposta_llm, caso.contexto)

        # Scorer 2: Schema Adherence (só se tem SQL)
        if caso.sql_gerado:
            r_schema = avaliar_schema_adherence(caso.sql_gerado)
        else:
            # Sem SQL: score neutro (1.0)
            from src.scorers.schema_adherence import SchemaAdherenceResult
            r_schema = SchemaAdherenceResult(
                score=1.0, aprovado=True,
                colunas_detectadas=[], colunas_invalidas=[],
                tabelas_detectadas=[], tabelas_invalidas=[],
                justificativa="Sem SQL gerado.",
            )

        # Scorer 3: Detecção de Alucinações
        r_alucinacao = detectar_alucinacoes(caso.resposta_llm, caso.contexto)

        # Score ponderado
        score_geral = (
            r_fidelidade.score * self.PESOS["fidelidade"]
            + r_schema.score * self.PESOS["schema"]
            + r_alucinacao.score * self.PESOS["alucinacao"]
        )

        tempo_ms = (time.time() - inicio) * 1000

        return ResultadoCaso(
            caso_id=caso.id,
            pergunta=caso.pergunta,
            score_fidelidade=r_fidelidade.score,
            score_schema=r_schema.score,
            score_alucinacao=r_alucinacao.score,
            score_geral=round(score_geral, 4),
            aprovado=score_geral >= self.threshold,
            detalhes={
                "fidelidade": {
                    "score": r_fidelidade.score,
                    "claims_nao_suportados": r_fidelidade.claims_nao_suportados[:3],
                    "justificativa": r_fidelidade.justificativa,
                },
                "schema": {
                    "score": r_schema.score,
                    "colunas_invalidas": r_schema.colunas_invalidas,
                    "tabelas_invalidas": r_schema.tabelas_invalidas,
                    "justificativa": r_schema.justificativa,
                },
                "alucinacao": {
                    "score": r_alucinacao.score,
                    "total_detectadas": len(r_alucinacao.alucinacoes_detectadas),
                    "justificativa": r_alucinacao.justificativa,
                },
            },
            tempo_ms=tempo_ms,
        )

    def executar_suite(
        self,
        caminho_suite: str | Path,
    ) -> RelatorioEval:
        """
        Executa todos os casos de um arquivo JSON de suite.

        Args:
            caminho_suite: Caminho para o JSON com os casos de teste.

        Returns:
            RelatorioEval com scores consolidados.
        """
        caminho_suite = Path(caminho_suite)
        with open(caminho_suite, encoding="utf-8") as f:
            dados = json.load(f)

        casos = [
            CasoTeste(
                id=c["id"],
                pergunta=c["pergunta"],
                contexto=c.get("contexto", ""),
                resposta_llm=c["resposta_llm"],
                sql_gerado=c.get("sql_gerado", ""),
                resposta_esperada=c.get("resposta_esperada", ""),
                tags=c.get("tags", []),
            )
            for c in dados["casos"]
        ]

        resultados = [self.avaliar_caso(caso) for caso in casos]

        aprovados = sum(1 for r in resultados if r.aprovado)
        n = len(resultados)

        return RelatorioEval(
            total_casos=n,
            casos_aprovados=aprovados,
            taxa_aprovacao=aprovados / n if n > 0 else 0.0,
            score_medio_fidelidade=sum(r.score_fidelidade for r in resultados) / n if n > 0 else 0,
            score_medio_schema=sum(r.score_schema for r in resultados) / n if n > 0 else 0,
            score_medio_alucinacao=sum(r.score_alucinacao for r in resultados) / n if n > 0 else 0,
            score_medio_geral=sum(r.score_geral for r in resultados) / n if n > 0 else 0,
            resultados=resultados,
        )
