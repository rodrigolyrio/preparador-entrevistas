"""Rotas HTTP do contrato do módulo."""

from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .modelos import Entrada, IniciarSimulacao, IniciarSimulacaoDaSessao, RespostaSimulacao, SessaoIniciada
from .servico import ErroFidelidade, Servico, SessaoInexistente


def criar_app(servico: Servico) -> FastAPI:
    app = FastAPI(title="Preparador de Entrevistas", version="0.1.0")

    @app.post("/contrato/iniciar", response_model=SessaoIniciada)
    def iniciar_preparacao(entrada: Entrada) -> SessaoIniciada:
        id_sessao, mensagem = servico.iniciar(entrada.vaga_alvo, entrada.curriculo)
        return SessaoIniciada(id_sessao=id_sessao, mensagem=mensagem)

    @app.get("/contrato/resultado/{id_sessao}")
    def resultado(id_sessao: str):
        """Devolve as saídas da sessão: plano de preparação e, se houve simulação, o relatório da entrevista."""
        try:
            return servico.resultado(id_sessao)
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ErroFidelidade, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/contrato/simulacao/{id_sessao}/iniciar", response_model=SessaoIniciada)
    def iniciar_simulacao_da_sessao(id_sessao: str, entrada: IniciarSimulacaoDaSessao) -> SessaoIniciada:
        """Começa a simulação na mesma sessão do preparo (mesmo id_sessao)."""
        try:
            _, pergunta = servico.iniciar_simulacao_da_sessao(id_sessao, entrada.numero_perguntas)
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return SessaoIniciada(id_sessao=id_sessao, mensagem=pergunta)

    @app.post("/contrato/simulacao/iniciar", response_model=SessaoIniciada)
    def iniciar_simulacao(entrada: IniciarSimulacao) -> SessaoIniciada:
        id_sessao, pergunta = servico.iniciar_simulacao(
            entrada.vaga_alvo,
            entrada.curriculo,
            entrada.numero_perguntas,
        )
        return SessaoIniciada(id_sessao=id_sessao, mensagem=pergunta)

    @app.post("/contrato/simulacao/{id_sessao}/responder")
    def responder(id_sessao: str, entrada: RespostaSimulacao):
        try:
            avaliacao, proxima, concluida = servico.responder_simulacao(
                id_sessao,
                entrada.resposta,
            )
            return {
                "avaliacao": avaliacao,
                "proxima_pergunta": proxima,
                "concluida": concluida,
            }
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValueError, ValidationError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/contrato/simulacao/{id_sessao}/historico")
    def historico(id_sessao: str):
        try:
            return {"perguntas": servico.historico_simulacao(id_sessao)}
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/contrato/simulacao/{id_sessao}/resultado")
    def resultado_simulacao(id_sessao: str):
        try:
            return servico.relatorio_simulacao(id_sessao)
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/contrato/simulacao/sessoes")
    def sessoes_simulacao():
        return {"sessoes": servico.listar_sessoes_simulacao()}

    return app
