"""
Demo do EvalRunner: executa a suite de avaliação e exibe relatório completo.
Execute: python examples/run_evals.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import track
from src.eval_runner import EvalRunner

console = Console()
SUITE = Path(__file__).parent.parent / "evals" / "sample_test_suite.json"


def main():
    console.print(Panel(
        "[bold]LLM Evals Enterprise Guardrails[/bold]\n"
        "Avaliação de Fidelidade · Schema Adherence · Anti-Alucinação",
        title="🧪 Eval Runner",
        border_style="blue"
    ))

    runner = EvalRunner(threshold_aprovacao=0.70)
    relatorio = runner.executar_suite(SUITE)
    dados = relatorio.to_dict()

    # Tabela de resumo
    t_resumo = Table(title="📊 Resumo da Avaliação")
    t_resumo.add_column("Métrica", style="cyan")
    t_resumo.add_column("Valor", style="green")
    
    r = dados["resumo"]
    t_resumo.add_row("Total de casos", str(r["total_casos"]))
    t_resumo.add_row("Casos aprovados", str(r["casos_aprovados"]))
    t_resumo.add_row("Taxa de aprovação", r["taxa_aprovacao"])
    t_resumo.add_row("Score Geral (médio)", str(r["score_medio_geral"]))
    t_resumo.add_row("Score Fidelidade (médio)", str(r["score_fidelidade"]))
    t_resumo.add_row("Score Schema (médio)", str(r["score_schema"]))
    t_resumo.add_row("Score Anti-Alucinação (médio)", str(r["score_alucinacao"]))
    console.print(t_resumo)

    # Tabela de resultados por caso
    t_casos = Table(title="📋 Resultados por Caso de Teste")
    t_casos.add_column("ID", style="cyan", width=10)
    t_casos.add_column("Pergunta", width=40)
    t_casos.add_column("Score Geral", justify="right")
    t_casos.add_column("Status", justify="center")
    t_casos.add_column("Tempo (ms)", justify="right")

    for res in dados["resultados"]:
        status = "✅ PASSOU" if res["aprovado"] else "❌ REPROVADO"
        cor = "green" if res["aprovado"] else "red"
        t_casos.add_row(
            res["id"],
            res["pergunta"][:40] + "..." if len(res["pergunta"]) > 40 else res["pergunta"],
            f"{res['score_geral']:.3f}",
            f"[{cor}]{status}[/{cor}]",
            f"{res['tempo_ms']:.1f}",
        )
    console.print(t_casos)

    # Detalhes dos casos reprovados
    reprovados = [r for r in relatorio.resultados if not r.aprovado]
    if reprovados:
        console.print(f"\n[bold red]⚠️  {len(reprovados)} caso(s) reprovado(s):[/bold red]")
        for r in reprovados:
            console.print(Panel(
                f"**ID:** {r.caso_id}\n"
                f"**Score:** {r.score_geral:.3f}\n"
                f"**Fidelidade:** {r.score_fidelidade:.3f} | "
                f"**Schema:** {r.score_schema:.3f} | "
                f"**Anti-Aluc:** {r.score_alucinacao:.3f}\n\n"
                f"**Problemas:**\n"
                + "\n".join(
                    f"- [{v['tipo']}] {v['trecho']}"
                    for v in r.detalhes.get("alucinacao", {}).get("alucinacoes_detectadas", [])[:3]
                    if isinstance(v, dict)
                ),
                title=f"[red]{r.caso_id}[/red]",
                border_style="red"
            ))
    else:
        console.print("[bold green]✅ Todos os casos aprovados![/bold green]")


if __name__ == "__main__":
    main()
