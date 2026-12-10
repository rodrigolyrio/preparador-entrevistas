"""AgentOS, vaga em texto (F1) e erro de limite de requisições (429), sem acessar a rede."""

import json
from dataclasses import dataclass

import pytest
from agno.db.sqlite import SqliteDb
from agno.exceptions import ModelProviderError
from fastapi.testclient import TestClient

from preparador_entrevistas import cli
from preparador_entrevistas.api import criar_agent_os, criar_app
from preparador_entrevistas.servico import ErroFidelidade, ErroModelo, Servico

from conftest import ModeloRoteirizado

TEXTO_VAGA = """Analista de Dados Júnior - Vértice Logística (Vitória - ES, híbrido)
Buscamos analista júnior para construir painéis de entregas. Requisitos: SQL intermediário; Power BI básico.
Desejável: Git. Benefícios: vale-refeição."""


def _vaga_json(titulo="Analista de Dados Júnior", empresa="Vértice Logística", requisitos=None):
    return json.dumps({
        "titulo": titulo, "empresa": empresa, "cidade": "Vitória - ES", "regime": "hibrido", "nivel": "junior",
        "descricao": "Vaga de analista de dados júnior para painéis de entregas.",
        "requisitos": requisitos if requisitos is not None else [
            {"descricao": "SQL intermediário", "habilidade": "SQL", "nivel_minimo": "intermediario", "obrigatorio": True},
            {"descricao": "Git", "habilidade": "Git", "nivel_minimo": None, "obrigatorio": False},
        ],
        "responsabilidades": ["Construir painéis de entregas"], "beneficios": ["vale-refeição"],
    }, ensure_ascii=False)


# ------------------------------------------------------------------ AgentOS

def test_agentos_mostra_os_agentes_e_mantem_as_rotas_do_contrato(fabrica):
    servico, _ = fabrica()
    app = criar_agent_os(servico).get_app()
    cliente = TestClient(app)
    assert {a["id"] for a in cliente.get("/agents").json()} == {"preparador-coach", "preparador-entrevistador"}
    rotas = set(app.openapi()["paths"])
    assert "/contrato/iniciar" in rotas and "/contrato/resultado/{id_sessao}" in rotas


# ------------------------------------------------------------- F1: vaga em texto

def test_vaga_do_texto_vira_vaga_alvo_valida(fabrica):
    servico, _ = fabrica(_vaga_json())
    vaga = servico.vaga_do_texto(TEXTO_VAGA, "f01")
    assert vaga.vaga.titulo == "Analista de Dados Júnior" and vaga.cabecalho.id_formando == "f01"
    assert vaga.cabecalho.modulo == "preparador_entrevistas" and vaga.vaga.id_vaga.startswith("v-")
    assert [r.habilidade for r in vaga.vaga.requisitos] == ["SQL", "Git"]


def test_vaga_do_texto_rejeita_o_que_nao_esta_no_texto(fabrica):
    inventada = _vaga_json(requisitos=[{"descricao": "Kubernetes avançado em produção", "habilidade": "Kubernetes",
                                        "nivel_minimo": "avancado", "obrigatorio": True}])
    servico, _ = fabrica(inventada, inventada)
    with pytest.raises(ErroFidelidade):
        servico.vaga_do_texto(TEXTO_VAGA, "f01")


def test_vaga_do_texto_aceita_singular_e_plural_do_mesmo_requisito(fabrica):
    """CT04: o texto diz "Windows e Linux básicos" e o modelo escreve "Conhecimento básico em Windows/Linux"."""
    texto = "Estágio em suporte técnico na empresa Beta Informática. Requisitos: Windows e Linux básicos; boa comunicação."
    json_vaga = _vaga_json(titulo="Estágio em suporte técnico", empresa="Beta Informática", requisitos=[
        {"descricao": "Conhecimento básico em Windows/Linux", "habilidade": "Windows", "nivel_minimo": "basico",
         "obrigatorio": True},
        {"descricao": "Boa comunicação", "habilidade": "Comunicação", "nivel_minimo": None, "obrigatorio": True},
    ])
    servico, modelo = fabrica(json_vaga)
    vaga = servico.vaga_do_texto(texto, "f01")
    assert vaga.vaga.empresa == "Beta Informática" and modelo.chamadas == 1


def test_vaga_do_texto_corrige_na_segunda_tentativa(fabrica):
    inventada = _vaga_json(empresa="Empresa Que Nao Existe")
    servico, modelo = fabrica(inventada, _vaga_json())
    assert servico.vaga_do_texto(TEXTO_VAGA, "f01").vaga.empresa == "Vértice Logística"
    assert modelo.chamadas == 2


def test_rota_iniciar_aceita_vaga_em_texto(fabrica, cv):
    servico, _ = fabrica(_vaga_json(), "Olá! Estas são as perguntas prováveis.")
    cliente = TestClient(criar_app(servico))
    r = cliente.post("/contrato/iniciar", json={"vaga_texto": TEXTO_VAGA, "curriculo": cv.model_dump(mode="json")})
    assert r.status_code == 200 and r.json()["id_sessao"]


def test_rota_iniciar_exige_um_formato_de_vaga_e_o_id_do_formando(fabrica, vaga):
    servico, _ = fabrica()
    cliente = TestClient(criar_app(servico))
    assert cliente.post("/contrato/iniciar", json={}).status_code == 422
    dois = {"vaga_alvo": vaga.model_dump(mode="json"), "vaga_texto": TEXTO_VAGA}
    assert cliente.post("/contrato/iniciar", json=dois).status_code == 422
    assert cliente.post("/contrato/iniciar", json={"vaga_texto": TEXTO_VAGA}).status_code == 422  # sem id_formando


def test_cli_conversar_com_vaga_em_texto(fabrica, monkeypatch, tmp_path, cv):
    from carreira_contratos import salvar
    from conftest import rascunho_plano

    servico, _ = fabrica(_vaga_json(), "Olá! Estas são as perguntas.", "Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL.", rascunho_plano())
    monkeypatch.setattr(cli, "criar_servico", lambda: (servico, None))
    monkeypatch.chdir(tmp_path)
    (tmp_path / "vaga.txt").write_text(TEXTO_VAGA, encoding="utf-8")
    salvar(cv, tmp_path / "cv.json")
    respostas = iter(["Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL.", "/fim"])
    args = cli.argparse.Namespace(entrada=[tmp_path / "cv.json"], vaga_texto=tmp_path / "vaga.txt", id_formando=None, saida=tmp_path / "plano.json")
    assert cli.cmd_conversar(args, entrada=lambda _: next(respostas)) == 0
    assert (tmp_path / "plano.json").exists()


# ------------------------------------------------------- erro 429 (limite da API)

@dataclass
class ModeloComLimite(ModeloRoteirizado):
    """Devolve erro 429 nas primeiras chamadas e depois responde normalmente."""

    falhas: int = 2
    status: int = 429

    def invoke(self, *args, **kwargs):
        if self.falhas > 0:
            self.falhas -= 1
            self.chamadas += 1
            raise ModelProviderError("rate limit", status_code=self.status)
        return super().invoke(*args, **kwargs)


def _servico_com_modelo(modelo, tmp_path):
    servico = Servico(modelo, SqliteDb(db_file=str(tmp_path / "limite.db")))
    servico.coach.delay_between_retries = 0   # sem esperar de verdade nos testes
    return servico


def test_erro_429_e_repetido_ate_funcionar(tmp_path, vaga, cv):
    modelo = ModeloComLimite(respostas=["Olá! Estas são as perguntas prováveis."], falhas=2)
    servico = _servico_com_modelo(modelo, tmp_path)
    _, mensagem = servico.iniciar(vaga, cv)
    assert "perguntas" in mensagem and modelo.chamadas == 3        # 2 falhas + 1 sucesso


def test_erro_429_persistente_vira_erro_claro_e_nao_texto_da_ia(tmp_path, vaga, cv):
    modelo = ModeloComLimite(respostas=["nunca chega"], falhas=99)
    servico = _servico_com_modelo(modelo, tmp_path)
    with pytest.raises(ErroModelo, match="rate limit"):
        servico.iniciar(vaga, cv)
    assert modelo.chamadas == 4                                     # 1 tentativa + 3 repetições


def test_simulacao_nao_usa_o_texto_do_erro_como_pergunta(tmp_path, vaga, cv):
    modelo = ModeloComLimite(respostas=["nunca chega"], falhas=99)
    servico = _servico_com_modelo(modelo, tmp_path)
    servico.entrevistador.delay_between_retries = 0
    with pytest.raises(ErroModelo):
        servico.iniciar_simulacao(vaga, cv, 2)


def test_api_responde_503_com_retry_after_quando_o_provedor_falha(tmp_path, vaga):
    modelo = ModeloComLimite(respostas=["nunca chega"], falhas=99)
    servico = _servico_com_modelo(modelo, tmp_path)
    cliente = TestClient(criar_app(servico))
    r = cliente.post("/contrato/iniciar", json={"vaga_alvo": vaga.model_dump(mode="json")})
    assert r.status_code == 503 and r.headers["retry-after"] == "30" and r.json()["erro"] == "provedor_de_ia"
