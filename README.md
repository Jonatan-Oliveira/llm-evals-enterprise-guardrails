# 🧪 LLM Evals Enterprise Guardrails

[![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python)](https://python.org)
[![Sem dependências pesadas](https://img.shields.io/badge/deps-pydantic%20%2B%20rich-orange)](requirements.txt)
[![Tests](https://img.shields.io/badge/pytest-19%20passed-brightgreen?logo=pytest)](tests/)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

> **Framework enterprise de avaliação de qualidade para agentes LLM** — sem dependências de ragas ou deepeval. Avalia **fidelidade**, **aderência ao schema SQL** e **detecção de alucinações** com scorers interpretáveis e 100% testáveis offline.

**Autor:** [Jonatan Oliveira](https://www.linkedin.com/in/jonatanoliveirap/) | [Linktree](https://linktr.ee/jonatanoliveiradev)

---

## 🏗️ Pipeline de Avaliação

```mermaid
flowchart LR
    A[📋 Suite JSON\n10 casos de teste] --> B[🏃 Eval Runner]
    
    B --> C[📐 Faithfulness\nFidelidade ao contexto]
    B --> D[🗄️ Schema Adherence\nSQL usa colunas reais?]
    B --> E[🔍 Hallucination\nDados inventados?]
    
    C --> F[⚖️ Score Ponderado\n40% · 35% · 25%]
    D --> F
    E --> F
    
    F --> G{Score ≥ 0.70?}
    G -->|✅ SIM| H[APROVADO]
    G -->|❌ NÃO| I[REPROVADO\n+ Detalhes]
    
    H --> J[📊 Relatório Rich]
    I --> J
```

---

## ✨ Scorers Implementados

| Scorer | Dimensão | Estratégia | Peso |
|---|---|---|---|
| `faithfulness.py` | Fidelidade | Token-overlap claims vs. contexto | 40% |
| `schema_adherence.py` | SQL válido | Extração de identificadores + validação | 35% |
| `hallucination_detector.py` | Anti-alucinação | Regex patterns + números inventados | 25% |

---

## 📁 Estrutura do Projeto

```
llm-evals-enterprise-guardrails/
├── src/
│   ├── eval_runner.py           # Orquestrador da suite de avaliação
│   └── scorers/
│       ├── faithfulness.py      # Scorer de fidelidade ao contexto
│       ├── schema_adherence.py  # Validação de SQL vs. schema real
│       └── hallucination_detector.py  # Detecção de dados inventados
├── evals/
│   └── sample_test_suite.json   # 10 casos de teste com SQL e contexto
├── tests/
│   └── test_scorers.py          # 17 testes unitários
├── examples/
│   └── run_evals.py             # Demo com relatório Rich completo
├── requirements.txt
└── pyproject.toml
```

---

## 🚀 Como Executar

### Instalar dependências

```bash
pip install -r requirements.txt
```

### Rodar a suite completa

```bash
python examples/run_evals.py
```

**Saída esperada:**

```
🧪 Eval Runner
╔════════════════════════════════╗
║ 📊 Resumo da Avaliação         ║
╠════════════════════════════════╣
║ Total de casos        │ 10    ║
║ Casos aprovados       │ 7     ║
║ Taxa de aprovação     │ 70.0% ║
║ Score Geral (médio)   │ 0.742 ║
╚════════════════════════════════╝
```

### Rodar os testes

```bash
pytest tests/ -v
```

---

## 📐 Como Funciona Cada Scorer

### 1. Faithfulness (Fidelidade)

Divide a resposta do LLM em afirmações (claims) e verifica se ≥60% dos tokens de cada uma aparecem no contexto recuperado.

```python
from src.scorers.faithfulness import avaliar_fidelidade

result = avaliar_fidelidade(
    resposta="O total foi R$ 1.234.567,89 em novembro.",
    contexto="Faturamento novembro: R$ 1.234.567,89.",
    threshold=0.7
)
print(result.score)        # 0.85
print(result.aprovado)     # True
```

### 2. Schema Adherence (SQL Válido)

Extrai tabelas e colunas do SQL gerado e valida contra o schema real do Lakehouse.

```python
from src.scorers.schema_adherence import avaliar_schema_adherence

result = avaliar_schema_adherence(
    "SELECT nm_produto, vl_preco_sugerido FROM dim_produto"
)
print(result.colunas_invalidas)   # [] — tudo válido
print(result.tabelas_invalidas)   # []
print(result.aprovado)            # True
```

### 3. Hallucination Detector (Anti-Alucinação)

Detecta números não presentes no contexto, superlativos absolutos e tabelas inventadas em prosa.

```python
from src.scorers.hallucination_detector import detectar_alucinacoes

result = detectar_alucinacoes(
    resposta="O sistema processou R$ 99.999.999,99 e é o melhor do Brasil.",
    contexto="Sem dados disponíveis.",
    threshold=0.75
)
print(len(result.alucinacoes_detectadas))  # 2+
print(result.aprovado)                     # False
```

---

## 🔧 Tecnologias

- **[Pydantic v2](https://docs.pydantic.dev/)** — Validação e tipagem dos resultados
- **[Rich](https://github.com/Textualize/rich)** — Relatórios coloridos no terminal
- **Python stdlib** — `re`, `json`, `dataclasses`, `pathlib` (zero dependências pesadas)

---

## 🆚 Por que não usar ragas ou deepeval?

| | ragas / deepeval | **Este projeto** |
|---|---|---|
| Dependências | Dezenas de pacotes (openai, etc.) | Apenas pydantic + rich |
| Requer API key | Sim (para LLM-as-judge) | ❌ Não — roda offline |
| Custo por avaliação | \$0.01–0.05 por caso | \$0.00 |
| Transparência | Black-box | 100% interpretável |
| Customização | Difícil | Fácil — código Python simples |
| Ideal para | Pesquisa acadêmica | **Enterprise offline / CI/CD** |
