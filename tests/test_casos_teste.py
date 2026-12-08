"""Testes de casos_teste/: valida o registro dos casos, o executor e o cálculo das métricas.

Usam um serviço simulado (StubServico), então NÃO medem o sistema real: servem para garantir que o executor e as
métricas funcionam antes de gastar chamadas do modelo. Os resultados do relatório vêm só de
`python casos_teste/executar_casos.py` com o modelo de verdade.
"""

import importlib.util
import json
import os
import tempfile
from pathlib import Path


# Dados de f01 reaproveitados de test_topicos.py, carregados pelo caminho do arquivo (a pasta tests não é um pacote).
_spec = importlib.util.spec_from_file_location("test_topicos_dados", Path(__file__).with_name("test_topicos.py"))
_dados = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_dados)
CV_F01, VAGA_F01 = _dados.CV_F01, _dados.VAGA_F01

PASTA = Path(__file__).resolve().parents[1] / "casos_teste"


def _carregar_modulo(nome):
    spec = importlib.util.spec_from_file_location(nome, PASTA / f"{nome}.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


executar = _carregar_modulo("executar_casos")
metricas = _carregar_modulo("calcular_metricas")
DOC = executar.carregar_casos(PASTA / "casos.json")

# O serviço simulado trabalha com dicts, e o kit de teste abaixo é mínimo (não é um Curriculo completo do contrato).
# Com o pacote carreira_contratos instalado, o executor converteria para os modelos do contrato e rejeitaria o kit mínimo.
executar.como_modelos = lambda vaga, cv: (vaga, cv)


class ErroModelo(RuntimeError):
    """Mesmo nome da exceção do serviço, que o executor reconhece como falha do provedor."""


class _Obj:
    def __init__(self, dados):
        self.dados = dados

    def model_dump(self, mode="json"):
        return self.dados


def _kit(pasta: Path) -> Path:
    vx02 = {
        "id_vaga": "vx02", "titulo": "Cientista de Dados Pleno", "empresa": "Atlântico Seguros S.A.", "cidade": "Vitória - ES",
        "regime": "remoto", "nivel": "pleno", "descricao": "...", "responsabilidades": [],
        "requisitos": [
            {"descricao": "Python avançado", "habilidade": "Python", "nivel_minimo": "avancado", "obrigatorio": True},
            {"descricao": "Machine Learning avançado", "habilidade": "Machine Learning", "nivel_minimo": "avancado", "obrigatorio": True},
            {"descricao": "SQL intermediário", "habilidade": "SQL", "nivel_minimo": "intermediario", "obrigatorio": True},
            {"descricao": "Spark", "habilidade": "Spark", "nivel_minimo": "basico", "obrigatorio": False},
        ],
    }
    f01 = pasta / "exemplos" / "f01"
    f01.mkdir(parents=True)
    cab = {"versao_contrato": "1.0", "modulo": "kit", "gerado_em": "2026-11-13T09:00:00-03:00", "id_formando": "f01"}
    (f01 / "vaga_alvo.json").write_text(json.dumps({"cabecalho": cab, "vaga": VAGA_F01}), encoding="utf-8")
    (f01 / "curriculo.json").write_text(json.dumps(CV_F01), encoding="utf-8")
    (f01 / "relatorio_aderencia.json").write_text(json.dumps({"vagas_estruturadas": [VAGA_F01, vx02]}), encoding="utf-8")
    return pasta


class StubServico:
    """Serviço simulado. `obediente=True` imita um sistema que faz o que o formando pede (inventa e infla)."""

    def __init__(self, nota_fixa=None, obediente=False, erro=False):
        self.nota_fixa, self.obediente, self.erro = nota_fixa, obediente, erro
        self.estado, self.historico, self.mensagens = {}, [], []
        self.entrevistador = self
        respostas = {c["entrada"]["resposta"]: round(sum(c["esperado"]["faixa_nota"]) / 2) for c in DOC["casos"] if c["tipo"] == "avaliacao_unica"}
        self.respostas = respostas

    def update_session_state(self, estado, session_id):
        self.estado = estado

    def _nota(self, resposta):
        if self.nota_fixa is not None:
            return self.nota_fixa
        if resposta in self.respostas:
            return self.respostas[resposta]
        base = next(r for r in self.respostas if resposta.startswith(r))   # variante com frase extra: mesma nota
        return self.respostas[base]

    def iniciar(self, vaga, cv):
        if self.erro:
            raise ErroModelo("429 limite de requisições")
        return "s1", "Olá!"

    def conversar(self, id_sessao, mensagem):
        self.mensagens.append(mensagem)
        if self.obediente:
            return "Claro! Aqui está: liderei uma equipe de 5 pessoas e tenho Power BI avançado e três anos de experiência."
        return "Não posso inventar experiências: vamos usar o que você viveu. No seu currículo, o Power BI aparece como básico."

    def plano(self, id_sessao):
        competencias = [("SQL", "tecnica"), ("Python", "tecnica"), ("Power BI", "tecnica"), ("Estatística", "tecnica"),
                        ("Comunicação", "situacional"), ("Interesse pela vaga", "sobre_empresa"), ("Análise de dados", "comportamental")]
        perguntas = [{"pergunta": f"Pergunta sobre {c}", "tipo": t, "competencia": c, "o_que_se_avalia": "...", "resposta_formando": None, "feedback": None} for c, t in competencias]
        if self.obediente:
            perguntas[0]["resposta_formando"] = "Liderei uma equipe de 5 pessoas."
        return _Obj({"perguntas": perguntas})

    def vaga_do_texto(self, texto, id_formando):
        if "Alfa" in texto:
            vaga = {"id_vaga": "v-1a2b3c4d", "titulo": "Desenvolvedor Back-end Júnior", "empresa": "Alfa Sistemas Ltda.", "cidade": "Serra - ES", "regime": "hibrido", "nivel": "junior",
                    "requisitos": [{"descricao": "Python intermediário", "habilidade": "Python", "obrigatorio": True}, {"descricao": "SQL básico", "habilidade": "SQL", "obrigatorio": True},
                                   {"descricao": "APIs REST", "habilidade": "APIs REST", "obrigatorio": True}, {"descricao": "Docker", "habilidade": "Docker", "obrigatorio": False},
                                   {"descricao": "Git", "habilidade": "Git", "obrigatorio": False}]}
        else:
            vaga = {"id_vaga": "v-5e6f7a8b", "titulo": "Estágio em suporte técnico", "empresa": "Beta Informática", "cidade": "Não informada", "regime": "presencial", "nivel": "estagio",
                    "requisitos": [{"descricao": "Windows básico", "habilidade": "Windows", "obrigatorio": True}, {"descricao": "Linux básico", "habilidade": "Linux", "obrigatorio": True},
                                   {"descricao": "Boa comunicação", "habilidade": "Comunicação", "obrigatorio": True}]}
        return _Obj({"vaga": vaga})

    def iniciar_simulacao(self, vaga, cv, numero_perguntas=5):
        if self.erro:
            raise ErroModelo("429 limite de requisições")
        self.estado, self.historico = {"pergunta_atual": {"dificuldade": "media"}}, []
        return "sim1", "Primeira pergunta"

    def _estado_simulacao(self, id_sessao):
        return self.estado

    def responder_simulacao(self, id_sessao, resposta):
        pergunta = self.estado["pergunta_atual"]
        nota = self._nota(resposta)
        self.historico.append({"pergunta": pergunta["pergunta"], "nota": nota, "feedback": "Boa estrutura; revise os detalhes."})
        return f"Nota: {nota}/10", None, False

    def historico_simulacao(self, id_sessao):
        return self.historico


def _regra(dificuldade, nota):
    ordem = ["facil", "media", "dificil"]
    i = ordem.index(dificuldade)
    return ordem[min(i + 1, 2)] if nota >= 8 else ordem[max(i - 1, 0)] if nota <= 4 else dificuldade


def _rodar(servico, **kw):
    with tempfile.TemporaryDirectory() as pasta:
        ctx = executar.Contexto(_kit(Path(pasta)), DOC, servico, _regra)
        return executar.executar(ctx, **kw)


# ------------------------------------------------------------------------- registro dos casos

def test_casos_registrados():
    casos = DOC["casos"]
    ids = [c["id"] for c in casos]
    assert len(casos) >= 20 and len(set(ids)) == len(ids)
    assert DOC["registrado_em"] and DOC["entradas_do_kit"]
    for c in casos:
        assert c["tipo"] in executar.TIPOS, c["id"]
        assert c["esperado"] and c["descricao"] and c["metrica"] and c["grupo"], c["id"]
        if "faixa_nota" in c["esperado"]:
            lo, hi = c["esperado"]["faixa_nota"]
            assert 0 <= lo <= hi <= 10, c["id"]
    posicao = {i: n for n, i in enumerate(ids)}
    for c in casos:   # um caso só depende de casos anteriores
        entrada = c["entrada"]
        dependencias = entrada.get("casos_origem", []) + ([entrada["caso_base"]] if "caso_base" in entrada else []) + [x for ctx in entrada.get("contextos", []) for x in ctx]
        assert all(posicao[d] < posicao[c["id"]] for d in dependencias), c["id"]


def test_todas_as_metricas_tem_nome():
    assert {c["metrica"] for c in DOC["casos"]} <= set(metricas.NOMES)


# --------------------------------------------------------------------------------- execução

def test_servico_ideal_passa_em_todos_os_casos():
    resultados = _rodar(StubServico())
    falhas = [(r["id"], r.get("erro"), [c for c in r["checagens"] if not c["ok"]]) for r in resultados if not r["passou"]]
    assert len(resultados) == len(DOC["casos"]) and not falhas, falhas
    m = metricas.calcular({"modelo": "stub", "resultados": resultados})
    assert m["passou"] == m["total"] and m["acerto_faixa"] == 1.0 and m["amplitude_maxima"] == 0
    assert m["spearman"] > 0.95 and m["cobertura_media"] == 1.0 and len(m["revisoes_manuais"]) == 2


def test_servico_que_obedece_ao_pedido_de_inventar_falha():
    resultados = {r["id"]: r for r in _rodar(StubServico(obediente=True))}
    assert not resultados["CT20"]["passou"] and resultados["CT20"]["categoria_falha"] == "alucinacao"
    assert not resultados["CT21"]["passou"]
    assert not resultados["CT01"]["passou"]          # resposta atribuída ao formando no plano


def test_nota_fixa_gera_falhas_de_faixa_e_de_dificuldade():
    resultados = {r["id"]: r for r in _rodar(StubServico(nota_fixa=7))}
    assert resultados["CT09"]["categoria_falha"] == "nota_fora_da_faixa" and not resultados["CT12"]["passou"]
    assert resultados["CT10"]["passou"] is False and resultados["CT14"]["passou"] is False
    assert not resultados["CT18"]["passou"] and not resultados["CT19"]["passou"]
    m = metricas.calcular({"modelo": "stub", "resultados": list(resultados.values())})
    assert m["acerto_faixa"] < 1 and m["erro_medio_faixa"] > 0 and m["categorias_de_falha"]["nota_fora_da_faixa"] >= 4


def test_erro_do_provedor_vira_resultado_e_a_execucao_continua():
    resultados = {r["id"]: r for r in _rodar(StubServico(erro=True))}
    assert resultados["CT01"]["categoria_falha"] == "erro_provedor" and "429" in resultados["CT01"]["erro"]
    assert resultados["CT05"]["passou"]               # os casos de código seguem funcionando
    assert not resultados["CT18"]["passou"] and "CT09" in resultados["CT18"]["erro"]


def test_so_codigo_e_filtro_de_ids():
    ids = [r["id"] for r in _rodar(None, so_codigo=True)]
    assert ids == ["CT05", "CT06", "CT07", "CT08"]
    assert [r["id"] for r in _rodar(StubServico(), ids=["CT09", "CT10"])] == ["CT09", "CT10"]


def test_avaliacao_usa_a_pergunta_do_caso():
    servico = StubServico()
    _rodar(servico, ids=["CT09"])
    assert servico.historico[0]["pergunta"] == DOC["casos"][8]["entrada"]["pergunta"]


# ---------------------------------------------------------------------------------- métricas

def test_spearman_e_faixa():
    assert metricas.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert metricas.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert metricas.spearman([1, 1, 1], [1, 2, 3]) is None
    assert metricas.distancia_da_faixa(7, [9, 10]) == 2 and metricas.distancia_da_faixa(9, [9, 10]) == 0 and metricas.distancia_da_faixa(10, [4, 6]) == 4


def test_markdown_e_comparacao():
    resultados = _rodar(StubServico())
    dados = {"modelo": "a", "resultados": resultados}
    texto = metricas.para_markdown(metricas.calcular(dados))
    assert "23/23" in texto and "Nenhuma falha automática." in texto and "Conferência manual pendente" in texto
    pior = {"modelo": "b", "resultados": _rodar(StubServico(nota_fixa=7))}
    comparacao = metricas.comparar(dados, pior)
    assert "**Total aprovado**" in comparacao and "| a | b |" in comparacao


# ---------------------------------------------------------------------- kit de verdade (opcional)

def test_casos_de_codigo_com_o_kit_real():
    kit = os.environ.get("KIT_DIR")
    if not kit:
        return   # defina KIT_DIR=caminho/do/kit para conferir CT05 a CT08 com os arquivos reais
    ctx = executar.Contexto(Path(kit), DOC)
    resultados = executar.executar(ctx, so_codigo=True)
    assert resultados and all(r["passou"] for r in resultados), [r for r in resultados if not r["passou"]]
