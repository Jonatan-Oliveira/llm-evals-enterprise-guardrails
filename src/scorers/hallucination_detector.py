"""
Detector de Alucinações (Hallucination Detector):
Identifica quando o LLM inventa dados numéricos, tabelas, campos ou
afirmações factuais que não estão no contexto fornecido.

Combina heurísticas de padrão regex com análise de consistência.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field


@dataclass
class HallucinationResult:
    score: float            # 0.0 (tudo alucinado) a 1.0 (sem alucinações)
    aprovado: bool
    alucinacoes_detectadas: list[dict]  # {tipo, trecho, motivo}
    justificativa: str


# Padrões suspeitos de alucinação em contexto de dados
PADROES_SUSPEITOS = [
    # Números muito específicos sem contexto
    (r"\b\d{1,3}(?:\.\d{3})+(?:,\d{2})?\b", "número_formatado_sem_contexto",
     "Número formatado específico sem referência no contexto"),
    
    # Percentuais muito precisos
    (r"\b\d+[,\.]\d{2,4}\s*%", "percentual_preciso",
     "Percentual com casas decimais não encontrado no contexto"),
    
    # Datas específicas inventadas
    (r"\b(?:janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)"
     r"\s+de\s+\d{4}\b", "data_específica",
     "Data específica mencionada sem estar no contexto"),
    
    # Afirmações categóricas sobre rankings
    (r"\b(?:maior|menor|melhor|pior|mais\s+alto|mais\s+baixo)\s+(?:de\s+todos|do\s+brasil|do\s+mercado)\b",
     "superlativo_absoluto",
     "Superlativo absoluto sem dados comparativos no contexto"),
]


def _verificar_numero_no_contexto(numero: str, contexto: str) -> bool:
    """Verifica se um número específico aparece no contexto."""
    # Normaliza separadores
    num_normalizado = numero.replace(".", "").replace(",", ".")
    return num_normalizado in contexto or numero in contexto


def detectar_alucinacoes(
    resposta: str,
    contexto: str,
    threshold: float = 0.75
) -> HallucinationResult:
    """
    Detecta potenciais alucinações na resposta do LLM.

    Estratégias:
    1. Detecta números específicos não presentes no contexto
    2. Identifica padrões linguísticos de certeza sem base
    3. Verifica tabelas/campos mencionados que não estão no contexto

    Args:
        resposta: Resposta gerada pelo LLM
        contexto: Dados reais fornecidos como contexto
        threshold: Score mínimo para aprovação

    Returns:
        HallucinationResult com lista de alucinações detectadas
    """
    alucinacoes: list[dict] = []

    # Check 1: Números específicos não presentes no contexto
    numeros = re.findall(r"\b\d[\d.,]+\b", resposta)
    for num in numeros:
        if len(num) > 3 and not _verificar_numero_no_contexto(num, contexto):
            alucinacoes.append({
                "tipo": "numero_inventado",
                "trecho": num,
                "motivo": f"Número '{num}' não encontrado no contexto fornecido",
            })

    # Check 2: Padrões linguísticos suspeitos
    for padrao, tipo, motivo in PADROES_SUSPEITOS:
        matches = re.findall(padrao, resposta, re.IGNORECASE)
        for match in matches:
            if isinstance(match, tuple):
                match = " ".join(match)
            if match.strip() and match not in contexto:
                alucinacoes.append({
                    "tipo": tipo,
                    "trecho": match.strip(),
                    "motivo": motivo,
                })

    # Check 3: Nomes de tabelas/colunas inexistentes mencionados na resposta
    # (complementar ao schema_adherence — focado em prosa, não em SQL)
    tabelas_mencionadas = re.findall(
        r"\b((?:fato|dim|silver|bronze|gold)_\w+)\b",
        resposta, re.IGNORECASE
    )
    tabelas_validas = {
        "fato_pedido", "fato_faturamento", "dim_cliente", "dim_produto",
        "dim_filial", "dim_vendedor", "fato_financeiro",
    }
    for tabela in set(t.lower() for t in tabelas_mencionadas):
        if tabela not in tabelas_validas and tabela not in contexto.lower():
            alucinacoes.append({
                "tipo": "tabela_inventada",
                "trecho": tabela,
                "motivo": f"Tabela '{tabela}' não está no schema conhecido nem no contexto",
            })

    # Calcula score: penaliza por número de alucinações
    # (diminui 0.1 por alucinação, mínimo 0)
    score = max(0.0, 1.0 - len(alucinacoes) * 0.1)
    aprovado = score >= threshold

    justificativa = (
        f"{len(alucinacoes)} possível(is) alucinação(ões) detectada(s). "
        f"Score: {score:.2f} ({'PASSOU' if aprovado else 'REPROVADO'}, threshold: {threshold})."
    )

    return HallucinationResult(
        score=round(score, 4),
        aprovado=aprovado,
        alucinacoes_detectadas=alucinacoes,
        justificativa=justificativa,
    )
