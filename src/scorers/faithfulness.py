"""
Scorer de Fidelidade (Faithfulness):
Verifica se a resposta do LLM é baseada nos dados recuperados (contexto),
sem inventar fatos não presentes na fonte.

Implementa o padrão LLM-as-judge sem dependência de bibliotecas pesadas.
"""
from __future__ import annotations
import re
from dataclasses import dataclass


@dataclass
class FaithfulnessResult:
    score: float          # 0.0 a 1.0
    aprovado: bool        # True se score >= threshold
    claims_total: int     # Total de afirmações na resposta
    claims_suportados: int  # Afirmações encontradas no contexto
    claims_nao_suportados: list[str]  # Afirmações sem suporte
    justificativa: str


def _tokenizar(texto: str) -> set[str]:
    """Extrai tokens normalizados (lowercase, sem pontuação)."""
    return set(re.findall(r"\b\w{3,}\b", texto.lower()))


def _extrair_claims(resposta: str) -> list[str]:
    """
    Divide a resposta em afirmações (claims) individuais.
    Estratégia: divide por ponto final (sem quebrar números decimais/milhar),
    ponto e vírgula, e nova linha.
    """
    partes = re.split(r"(?<!\d)\.(?!\d)|[;\n]", resposta)
    return [p.strip() for p in partes if len(p.strip()) > 20]


def avaliar_fidelidade(
    resposta: str,
    contexto: str,
    threshold: float = 0.7
) -> FaithfulnessResult:
    """
    Avalia se a resposta do LLM é fiel ao contexto recuperado.

    Estratégia token-overlap (baseline):
    - Divide a resposta em claims
    - Para cada claim, verifica se >=60% dos tokens aparecem no contexto
    - Score = proporção de claims suportados

    Args:
        resposta: Texto gerado pelo LLM
        contexto: Dados recuperados (resultado de query, documentos, etc.)
        threshold: Score mínimo para aprovação (padrão: 0.7)

    Returns:
        FaithfulnessResult com score, aprovação e detalhes
    """
    tokens_contexto = _tokenizar(contexto)
    claims = _extrair_claims(resposta)

    if not claims:
        return FaithfulnessResult(
            score=1.0,
            aprovado=True,
            claims_total=0,
            claims_suportados=0,
            claims_nao_suportados=[],
            justificativa="Resposta sem afirmações verificáveis.",
        )

    suportados = []
    nao_suportados = []

    for claim in claims:
        tokens_claim = _tokenizar(claim)
        if not tokens_claim:
            continue
        overlap = len(tokens_claim & tokens_contexto) / len(tokens_claim)
        if overlap >= 0.6:
            suportados.append(claim)
        else:
            nao_suportados.append(claim)

    score = len(suportados) / len(claims) if claims else 1.0
    aprovado = score >= threshold

    justificativa = (
        f"{len(suportados)}/{len(claims)} afirmações suportadas pelo contexto. "
        f"Score: {score:.2f} ({'PASSOU' if aprovado else 'REPROVADO'}, threshold: {threshold})."
    )

    return FaithfulnessResult(
        score=round(score, 4),
        aprovado=aprovado,
        claims_total=len(claims),
        claims_suportados=len(suportados),
        claims_nao_suportados=nao_suportados,
        justificativa=justificativa,
    )
