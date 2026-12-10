"""Rotas do contrato com id de sessão único (preparo + simulação), sem acessar a rede."""

import json

import pytest
from fastapi.testclient import TestClient

from preparador_entrevistas.api import criar_app

from conftest import rascunho_plano


def _pergunta(texto, competencia="SQL"):
    return json.dumps({"pergunta": texto, "tipo": "tecnica", "competencia": competencia})


NOTA = json.dumps({"nota": 8, "feedback": "Mantenha a clareza e inclua um resultado."})


@pytest.fixture
def corpo(vaga, cv):
    return {"vaga_alvo": vaga.model_dump(mode="json"), "curriculo": cv.model_dump(mode="json")}


def test_um_id_para_preparo_simulacao_e_resultado(fabrica, corpo):
    servico, _ = fabrica(
        "Olá! Estas são as perguntas prováveis.",            # coach: iniciar
        "Certo, vamos organizar essa resposta.",             # coach: conversar
        _pergunta("Como você usa SQL?"), NOTA,               # simulação: pergunta 1 e avaliação
        rascunho_plano(),                                    # extrator: plano (no resultado)
    )
    cliente = TestClient(criar_app(servico))

    id_sessao = cliente.post("/contrato/iniciar", json=corpo).json()["id_sessao"]
    servico.conversar(id_sessao, "Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL.")

    r = cliente.post(f"/contrato/simulacao/{id_sessao}/iniciar", json={"numero_perguntas": 1})
    assert r.status_code == 200 and r.json()["id_sessao"] == id_sessao

    r = cliente.post(f"/contrato/simulacao/{id_sessao}/responder", json={"resposta": "Uso GROUP BY na monitoria."})
    assert r.status_code == 200 and r.json()["concluida"] is True

    r = cliente.get(f"/contrato/resultado/{id_sessao}")
    assert r.status_code == 200
    saidas = r.json()
    assert set(saidas) == {"plano_preparacao_entrevista", "relatorio_entrevista"}
    assert saidas["relatorio_entrevista"]["nota_geral"] == 8.0
    assert saidas["relatorio_entrevista"]["cabecalho"]["modulo"] == "preparador_entrevistas"


def test_simulacao_avulsa_devolve_so_o_relatorio(fabrica, corpo):
    servico, _ = fabrica(_pergunta("Como você usa SQL?"), NOTA)
    cliente = TestClient(criar_app(servico))
    id_sessao = cliente.post("/contrato/simulacao/iniciar", json={**corpo, "numero_perguntas": 1}).json()["id_sessao"]
    cliente.post(f"/contrato/simulacao/{id_sessao}/responder", json={"resposta": "Uso GROUP BY."})
    saidas = cliente.get(f"/contrato/resultado/{id_sessao}").json()
    assert set(saidas) == {"relatorio_entrevista"}


def test_sessao_inexistente_da_404(fabrica):
    servico, _ = fabrica()
    cliente = TestClient(criar_app(servico))
    assert cliente.get("/contrato/resultado/nao-existe").status_code == 404
    assert cliente.post("/contrato/simulacao/nao-existe/iniciar", json={}).status_code == 404
    assert cliente.post("/contrato/simulacao/nao-existe/responder", json={"resposta": "oi"}).status_code == 404
    assert cliente.get("/contrato/simulacao/nao-existe/historico").status_code == 404
    assert cliente.get("/contrato/simulacao/nao-existe/resultado").status_code == 404


@pytest.mark.parametrize("numero_perguntas", [0, 21])
def test_api_rejeita_numero_de_perguntas_fora_do_limite(fabrica, corpo, numero_perguntas):
    servico, modelo = fabrica()
    cliente = TestClient(criar_app(servico))

    resposta = cliente.post(
        "/contrato/simulacao/iniciar",
        json={**corpo, "numero_perguntas": numero_perguntas},
    )

    assert resposta.status_code == 422
    assert modelo.chamadas == 0


@pytest.mark.parametrize("resposta", ["", "   "])
def test_api_rejeita_resposta_vazia_sem_chamar_avaliador_ou_alterar_historico(
    fabrica, corpo, vaga, cv, resposta,
):
    servico, modelo = fabrica(_pergunta("Como você usa SQL?"))
    cliente = TestClient(criar_app(servico))
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=1)
    chamadas = modelo.chamadas

    resultado = cliente.post(
        f"/contrato/simulacao/{id_sessao}/responder",
        json={"resposta": resposta},
    )

    assert resultado.status_code == 422
    assert modelo.chamadas == chamadas
    assert cliente.get(f"/contrato/simulacao/{id_sessao}/historico").json()["perguntas"] == []


def test_api_resposta_extra_retorna_422_sem_alterar_historico(fabrica, corpo):
    servico, modelo = fabrica(_pergunta("Como você usa SQL?"), NOTA)
    cliente = TestClient(criar_app(servico))
    id_sessao = cliente.post(
        "/contrato/simulacao/iniciar",
        json={**corpo, "numero_perguntas": 1},
    ).json()["id_sessao"]
    assert cliente.post(
        f"/contrato/simulacao/{id_sessao}/responder",
        json={"resposta": "Uso GROUP BY."},
    ).status_code == 200
    chamadas = modelo.chamadas
    historico = cliente.get(f"/contrato/simulacao/{id_sessao}/historico").json()

    resposta_extra = cliente.post(
        f"/contrato/simulacao/{id_sessao}/responder",
        json={"resposta": "Esta resposta extra não deve ser avaliada."},
    )

    assert resposta_extra.status_code == 422
    assert "já foi concluída" in resposta_extra.json()["detail"]
    assert modelo.chamadas == chamadas
    assert cliente.get(f"/contrato/simulacao/{id_sessao}/historico").json() == historico


def test_simulacao_sem_respostas_da_422(fabrica, corpo):
    servico, _ = fabrica(_pergunta("Como você usa SQL?"))
    cliente = TestClient(criar_app(servico))
    id_sessao = cliente.post("/contrato/simulacao/iniciar", json=corpo).json()["id_sessao"]
    assert cliente.get(f"/contrato/simulacao/{id_sessao}/resultado").status_code == 422
