"""Lógica do módulo: agentes do Agno e operações usadas pelas rotas do contrato e pela linha de comando."""

import json
import uuid
from typing import Optional, Union

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.base import Model

from carreira_contratos import Curriculo, PlanoPreparacaoEntrevista, VagaAlvo, novo_cabecalho

from .fidelidade import verificar_plano
from .modelos import RascunhoPlano

MODULO = "preparador_entrevistas"
ID_AGENTE_COACH = "preparador-coach"

REGRAS = [
    "Escreva em português do Brasil, com tom respeitoso e encorajador.",
    "Nunca invente experiências, projetos, habilidades, níveis ou resultados do formando: use apenas o que ele relatou na conversa e o que consta no currículo.",
    "Se o formando não tiver uma experiência para responder a uma pergunta, ajude-o a estruturar o que ele realmente viveu, ou diga que ele pode admitir que não tem essa experiência e falar do que está aprendendo.",
    "O feedback se restringe às competências da vaga; nunca avalie atributos pessoais (idade, gênero, origem, aparência, sotaque).",
]


class ErroFidelidade(RuntimeError):
    def __init__(self, problemas: list[str]):
        super().__init__("; ".join(problemas))
        self.problemas = problemas


class SessaoInexistente(KeyError):
    pass


def _contexto(vaga: VagaAlvo, cv: Optional[Curriculo]) -> str:
    partes = ["Vaga-alvo (JSON):", vaga.vaga.model_dump_json()]
    if cv is not None:
        partes += ["Currículo do formando (JSON):", cv.model_dump_json(exclude={"cabecalho"})]
    else:
        partes += ["O formando não enviou currículo: use somente o que ele disser na conversa."]
    return "\n".join(partes)


class Servico:
    def __init__(self, modelo: Union[Model, str], db: SqliteDb, telemetria: bool = False, tentativas_fidelidade: int = 2):
        comum = dict(model=modelo, telemetry=telemetria, retries=3, delay_between_retries=5, exponential_backoff=True)
        self.tentativas_fidelidade = tentativas_fidelidade
        self.coach = Agent(
            id=ID_AGENTE_COACH, name="Coach de entrevistas", db=db,
            description="Prepara o formando para a entrevista de uma vaga específica.",
            instructions=[
                "Você é um coach de entrevistas. Prepare o formando para a entrevista da vaga que está no estado da sessão.",
                "Seja breve: no máximo 10 linhas por resposta, texto simples, sem tabelas, sem emojis e sem títulos grandes.",
                "Na primeira mensagem, liste de 6 a 8 perguntas prováveis (técnicas, comportamentais, situacionais e sobre a empresa), numeradas, com o que cada uma avalia em poucas palavras. Depois pergunte por qual o formando quer começar.",
                "Trabalhe UMA pergunta por vez. Peça que o formando conte a experiência dele e faça no máximo duas perguntas curtas por mensagem para completar a estrutura situação, tarefa, ação e resultado.",
                "Nunca dê exemplos com fatos, números, ferramentas ou resultados como se fossem do formando. Ao pedir um dado que falta, faça uma pergunta aberta, sem sugerir a resposta.",
                "Quando o formando responder, dê feedback curto (o que manter e o que melhorar) e, só com o que ele disse, mostre a resposta reorganizada em situação, tarefa, ação e resultado.",
                "Quando o formando pedir, indique tópicos técnicos a revisar com perguntas rápidas sobre cada um, sugira perguntas para ele fazer ao entrevistador e monte o checklist do dia da entrevista.",
                "A vaga e o currículo (se houver) estão no estado da sessão; use-os como única fonte de informações sobre o formando. Não atribua a uma experiência atividades de outra.",
            ] + REGRAS,
            add_session_state_to_context=True, add_history_to_context=True, num_history_runs=20, **comum,
        )
        self.extrator = Agent(
            name="Extrator do plano de preparação",
            instructions=[
                "Leia a conversa de preparação e monte o plano de preparação para a entrevista.",
                "Inclua as perguntas prováveis trabalhadas (e outras relevantes aos requisitos da vaga), cobrindo os requisitos obrigatórios.",
                "Em resposta_formando e feedback, registre apenas o que foi dito na conversa; deixe nulo quando a pergunta não foi trabalhada.",
            ] + REGRAS,
            output_schema=RascunhoPlano, **comum,
        )

    # ------------------------------------------------------------- conversação

    def iniciar(self, vaga: VagaAlvo, cv: Optional[Curriculo] = None) -> tuple[str, str]:
        id_sessao = str(uuid.uuid4())
        estado = {"vaga_alvo": vaga.model_dump(mode="json"), "curriculo": cv.model_dump(mode="json") if cv else None}
        saida = self.coach.run(
            "Olá! Quero me preparar para esta entrevista. Analise a vaga e liste as perguntas prováveis.",
            session_id=id_sessao, session_state=estado,
        )
        return id_sessao, str(saida.content)

    def conversar(self, id_sessao: str, mensagem: str) -> str:
        self._estado(id_sessao)
        return str(self.coach.run(mensagem, session_id=id_sessao).content)

    def _estado(self, id_sessao: str) -> dict:
        if self.coach.get_session(session_id=id_sessao) is None:
            raise SessaoInexistente(id_sessao)
        estado = self.coach.get_session_state(session_id=id_sessao) or {}
        if "vaga_alvo" not in estado:
            raise SessaoInexistente(id_sessao)
        return estado

    # ------------------------------------------------------------------- plano

    def plano(self, id_sessao: str) -> PlanoPreparacaoEntrevista:
        estado = self._estado(id_sessao)
        vaga = VagaAlvo.model_validate(estado["vaga_alvo"])
        cv = Curriculo.model_validate(estado["curriculo"]) if estado.get("curriculo") else None
        mensagens = [m for m in self.coach.get_chat_history(session_id=id_sessao) if m.role in ("user", "assistant") and m.content]
        conversa = [{"papel": m.role, "texto": m.content} for m in mensagens]
        fala_formando = "\n".join(str(m.content) for m in mensagens if m.role == "user")
        prompt = _contexto(vaga, cv) + "\n\nConversa (JSON):\n" + json.dumps(conversa, ensure_ascii=False)

        problemas: list[str] = []
        for _ in range(self.tentativas_fidelidade):
            entrada = prompt if not problemas else prompt + "\n\nCorrija estes problemas da versão anterior:\n- " + "\n- ".join(problemas)
            rascunho = self.extrator.run(entrada).content
            if not isinstance(rascunho, RascunhoPlano):
                rascunho = RascunhoPlano.model_validate_json(str(rascunho))
            problemas = verificar_plano(rascunho, fala_formando, cv)
            if not problemas:
                return PlanoPreparacaoEntrevista(
                    cabecalho=novo_cabecalho(MODULO, vaga.cabecalho.id_formando),
                    id_vaga=vaga.vaga.id_vaga, **rascunho.model_dump(),
                )
        raise ErroFidelidade(problemas)
