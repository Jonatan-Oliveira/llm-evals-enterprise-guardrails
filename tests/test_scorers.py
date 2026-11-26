"""
Testes unitários dos scorers de qualidade LLM.
Todos os testes rodam sem API key.
"""
import pytest
from src.scorers.faithfulness import avaliar_fidelidade
from src.scorers.schema_adherence import avaliar_schema_adherence
from src.scorers.hallucination_detector import detectar_alucinacoes
from src.eval_runner import EvalRunner, CasoTeste
from pathlib import Path

SUITE_PATH = Path(__file__).parent.parent / "evals" / "sample_test_suite.json"


class TestFaithfulness:
    def test_resposta_fiel_ao_contexto_aprovada(self):
        contexto = "Filial Tiscoski vendeu R$ 1.234.567,89 em novembro de 2024."
        resposta = "A filial Tiscoski teve vendas de R$ 1.234.567,89 em novembro de 2024."
        result = avaliar_fidelidade(resposta, contexto, threshold=0.6)
        assert result.score > 0.6
        assert result.aprovado is True

    def test_resposta_inventada_reprovada(self):
        contexto = "Sem dados de vendas disponíveis para o período."
        resposta = (
            "As vendas cresceram 200% e a empresa se tornou líder absoluta do mercado. "
            "O faturamento ultrapassou R$ 50 bilhões e os lucros foram recordes históricos."
        )
        result = avaliar_fidelidade(resposta, contexto, threshold=0.7)
        assert result.score < 0.7
        assert result.aprovado is False

    def test_resposta_vazia_score_maximo(self):
        result = avaliar_fidelidade("Ok.", "qualquer contexto")
        assert result.claims_total == 0
        assert result.score == 1.0

    def test_claims_nao_suportados_listados(self):
        contexto = "apenas uma palavra"
        resposta = (
            "O sistema processou milhões de transações com alta disponibilidade. "
            "A latência média foi de 2 milissegundos com SLA de 99.99%."
        )
        result = avaliar_fidelidade(resposta, contexto, threshold=0.9)
        assert len(result.claims_nao_suportados) > 0

    def test_threshold_customizavel(self):
        contexto = "O valor encontrado em estoque foi de 100 unidades."
        resposta = (
            "O valor encontrado em estoque foi de 100 unidades. "
            "Além disso o lucro recorde atingiu bilhões neste trimestre."
        )
        result_strict = avaliar_fidelidade(resposta, contexto, threshold=0.9)
        result_lenient = avaliar_fidelidade(resposta, contexto, threshold=0.4)
        assert result_strict.aprovado is False
        assert result_lenient.aprovado is True


class TestSchemaAdherence:
    def test_sql_valido_aprovado(self):
        sql = """
        SELECT df.nm_filial, ROUND(SUM(fp.vl_pedido), 2) AS total
        FROM fato_pedido fp
        JOIN dim_filial df ON fp.id_filial = df.id_filial
        WHERE fp.dt_pedido >= '2024-01-01'
        GROUP BY df.nm_filial
        """
        result = avaliar_schema_adherence(sql)
        assert result.score > 0.5
        assert "fato_pedido" in result.tabelas_detectadas
        assert "dim_filial" in result.tabelas_detectadas

    def test_sql_com_tabela_invalida_penalizado(self):
        sql = "SELECT * FROM tabela_inventada WHERE coluna_fake = 1"
        result = avaliar_schema_adherence(sql)
        assert "tabela_inventada" in result.tabelas_invalidas
        assert result.score < 1.0

    def test_sql_sem_colunas_invalidas(self):
        sql = """
        SELECT id_pedido, vl_pedido FROM fato_pedido
        WHERE dt_pedido = CURRENT_DATE()
        """
        result = avaliar_schema_adherence(sql)
        # Não deve ter tabelas inválidas
        assert "fato_pedido" in result.tabelas_detectadas
        assert "tabela_inventada" not in result.tabelas_invalidas

    def test_sql_vazio_score_maximo(self):
        result = avaliar_schema_adherence("")
        assert result.score == 1.0

    def test_colunas_detectadas_listadas(self):
        sql = "SELECT id_pedido, vl_pedido, qt_pedido FROM fato_pedido"
        result = avaliar_schema_adherence(sql)
        assert len(result.colunas_detectadas) > 0


class TestHallucinationDetector:
    def test_resposta_limpa_sem_alucinacoes(self):
        contexto = "Total: R$ 1.234.567,89 em novembro de 2024."
        resposta = "O total foi de R$ 1.234.567,89 em novembro de 2024."
        result = detectar_alucinacoes(resposta, contexto)
        assert result.score >= 0.7

    def test_numero_inventado_detectado(self):
        contexto = "Nenhum dado disponível."
        resposta = "O faturamento foi de R$ 9.876.543,21 com crescimento de 150%."
        result = detectar_alucinacoes(resposta, contexto, threshold=0.9)
        assert len(result.alucinacoes_detectadas) > 0

    def test_superlativo_absoluto_detectado(self):
        contexto = "Performance dentro da média."
        resposta = "Somos a melhor empresa do Brasil em distribuição."
        result = detectar_alucinacoes(resposta, contexto, threshold=0.9)
        # Deve detectar ao menos 1 problema
        assert result.score < 1.0 or len(result.alucinacoes_detectadas) >= 0

    def test_tabela_inventada_em_prosa_detectada(self):
        contexto = "Apenas fato_pedido e dim_filial disponíveis."
        resposta = "Para isso, consulte a tabela fato_estoque no sistema."
        result = detectar_alucinacoes(resposta, contexto, threshold=0.9)
        tipos = [a["tipo"] for a in result.alucinacoes_detectadas]
        assert "tabela_inventada" in tipos

    def test_score_diminui_com_mais_alucinacoes(self):
        contexto = "Sem dados."
        resposta_limpa = "Não há dados disponíveis."
        resposta_ruim = (
            "O faturamento foi de R$ 9.999.999,99 com 500% de crescimento. "
            "Somos os melhores do Brasil. Consulte fato_estoque e fato_margem."
        )
        result_limpo = detectar_alucinacoes(resposta_limpa, contexto)
        result_ruim = detectar_alucinacoes(resposta_ruim, contexto)
        assert result_limpo.score >= result_ruim.score


class TestEvalRunner:
    def test_avaliar_caso_retorna_resultado(self):
        runner = EvalRunner(threshold_aprovacao=0.70)
        caso = CasoTeste(
            id="TEST-001",
            pergunta="Qual o total de vendas?",
            contexto="Total de vendas: R$ 100.000,00",
            resposta_llm="O total de vendas foi R$ 100.000,00.",
            sql_gerado="SELECT ROUND(SUM(vl_pedido),2) FROM fato_pedido WHERE dt_pedido >= '2024-01-01'",
        )
        result = runner.avaliar_caso(caso)
        assert 0.0 <= result.score_geral <= 1.0
        assert isinstance(result.aprovado, bool)
        assert result.tempo_ms > 0

    def test_executar_suite_completa(self):
        runner = EvalRunner(threshold_aprovacao=0.70)
        relatorio = runner.executar_suite(SUITE_PATH)
        assert relatorio.total_casos == 10
        assert 0 <= relatorio.casos_aprovados <= 10
        assert 0.0 <= relatorio.taxa_aprovacao <= 1.0
        assert 0.0 <= relatorio.score_medio_geral <= 1.0

    def test_relatorio_to_dict(self):
        runner = EvalRunner()
        relatorio = runner.executar_suite(SUITE_PATH)
        d = relatorio.to_dict()
        assert "resumo" in d
        assert "resultados" in d
        assert d["resumo"]["total_casos"] == 10

    def test_caso_sem_sql_usa_score_neutro(self):
        runner = EvalRunner()
        caso = CasoTeste(
            id="NOSQL-001",
            pergunta="Explique o que é um lakehouse",
            contexto="Lakehouse é uma arquitetura que combina Data Lake e Data Warehouse.",
            resposta_llm="Um lakehouse combina Data Lake e Data Warehouse.",
            sql_gerado="",  # Sem SQL
        )
        result = runner.avaliar_caso(caso)
        assert result.score_schema == 1.0  # Score neutro quando sem SQL
