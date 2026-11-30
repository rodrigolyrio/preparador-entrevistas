"""Rotas HTTP do contrato do módulo."""

from agno.os import AgentOS
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .modelos import Entrada, IniciarSimulacao, IniciarSimulacaoDaSessao, RespostaSimulacao, SessaoIniciada
from .servico import ErroFidelidade, ErroModelo, Servico, SessaoInexistente


def criar_app(servico: Servico) -> FastAPI:
    app = FastAPI(title="Preparador de Entrevistas", version="0.1.0")

    @app.exception_handler(ErroModelo)
    def _erro_do_modelo(_requisicao, exc: ErroModelo):
        """Falha do provedor de IA (por exemplo, limite de requisições): pedir para tentar de novo."""
        return JSONResponse(status_code=503, content={"erro": "provedor_de_ia", "detalhe": str(exc)}, headers={"Retry-After": "30"})

    @app.post("/contrato/iniciar", response_model=SessaoIniciada, tags=["Contrato"])
    def iniciar_preparacao(entrada: Entrada) -> SessaoIniciada:
        """Inicia a preparação. Envie vaga_alvo (JSON) ou vaga_texto (texto colado), e o currículo se houver."""
        try:
            vaga, cv = servico.resolver_entrada(entrada)
        except ErroFidelidade as exc:
            raise HTTPException(status_code=422, detail={"erro": "fidelidade", "problemas": exc.problemas}) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        id_sessao, mensagem = servico.iniciar(vaga, cv)
        return SessaoIniciada(id_sessao=id_sessao, mensagem=mensagem)

    @app.get("/contrato/resultado/{id_sessao}", tags=["Contrato"])
    def resultado(id_sessao: str):
        """Devolve as saídas da sessão: plano de preparação e, se houve simulação, o relatório da entrevista."""
        try:
            return servico.resultado(id_sessao)
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ErroFidelidade, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/contrato/simulacao/{id_sessao}/iniciar", response_model=SessaoIniciada, tags=["Contrato"])
    def iniciar_simulacao_da_sessao(id_sessao: str, entrada: IniciarSimulacaoDaSessao) -> SessaoIniciada:
        """Começa a simulação na mesma sessão do preparo (mesmo id_sessao)."""
        try:
            _, pergunta = servico.iniciar_simulacao_da_sessao(id_sessao, entrada.numero_perguntas)
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return SessaoIniciada(id_sessao=id_sessao, mensagem=pergunta)

    @app.post("/contrato/simulacao/iniciar", response_model=SessaoIniciada, tags=["Simulação"])
    def iniciar_simulacao(entrada: IniciarSimulacao) -> SessaoIniciada:
        try:
            vaga, cv = servico.resolver_entrada(entrada)
        except ErroFidelidade as exc:
            raise HTTPException(status_code=422, detail={"erro": "fidelidade", "problemas": exc.problemas}) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        id_sessao, pergunta = servico.iniciar_simulacao(vaga, cv, entrada.numero_perguntas)
        return SessaoIniciada(id_sessao=id_sessao, mensagem=pergunta)

    @app.post("/contrato/simulacao/{id_sessao}/responder", tags=["Simulação"])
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

    @app.get("/contrato/simulacao/{id_sessao}/historico", tags=["Simulação"])
    def historico(id_sessao: str):
        try:
            return {"perguntas": servico.historico_simulacao(id_sessao)}
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/contrato/simulacao/{id_sessao}/resultado", tags=["Simulação"])
    def resultado_simulacao(id_sessao: str):
        try:
            return servico.relatorio_simulacao(id_sessao)
        except SessaoInexistente as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/contrato/simulacao/sessoes", tags=["Simulação"])
    def sessoes_simulacao():
        return {"sessoes": servico.listar_sessoes_simulacao()}

    return app


def criar_agent_os(servico: Servico, telemetria: bool = False) -> AgentOS:
    """Servidor AgentOS: mostra os agentes e as sessões na interface gráfica e acrescenta as rotas do contrato."""
    return AgentOS(
        id="preparador-entrevistas",
        name="Preparador de entrevistas",
        description="Módulo 5 do ecossistema: prepara o formando para a entrevista e simula a entrevista com avaliação.",
        agents=[servico.coach, servico.entrevistador],
        base_app=criar_app(servico),
        telemetry=telemetria,
    )
