"""Lógica do módulo: agentes do Agno e operações usadas pelas rotas do contrato e pela linha de comando."""

import json
import uuid
from pathlib import Path
from typing import Optional, Union

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.base import Model
from agno.run.base import RunStatus
from pydantic import ValidationError

from carreira_contratos import (
    Curriculo,
    PerguntaAvaliada,
    PlanoPreparacaoEntrevista,
    RelatorioEntrevista,
    VagaAlvo,
    novo_cabecalho,
)

from .fidelidade import limpar_nao_fieis, verificar_plano, verificar_vaga
from .modelos import RascunhoAvaliacao, RascunhoPergunta, RascunhoPlano, RascunhoSintese, RascunhoVaga, _simples
from .notas import nota_geral, notas_por_competencia, proxima_dificuldade
from .topicos import completar_listas, montar_material, pede_material, texto_para_coach

MODULO = "preparador_entrevistas"
ID_AGENTE_COACH = "preparador-coach"
ID_AGENTE_ENTREVISTADOR = "preparador-entrevistador"
ID_AGENTE_AVALIADOR = "preparador-avaliador"
ID_AGENTE_SINTETIZADOR = "preparador-sintetizador"
ID_AGENTE_LEITOR_VAGA = "preparador-leitor-vaga"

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


class ErroModelo(RuntimeError):
    """O provedor de IA falhou mesmo depois das novas tentativas (por exemplo, limite de requisições 429)."""


class SessaoInexistente(KeyError):
    pass


def _contexto(vaga: VagaAlvo, cv: Optional[Curriculo]) -> str:
    partes = ["Vaga-alvo (JSON):", vaga.vaga.model_dump_json()]
    if cv is not None:
        partes += ["Currículo do formando (JSON):", cv.model_dump_json(exclude={"cabecalho"})]
    else:
        partes += ["O formando não enviou currículo: use somente o que ele disser na conversa."]
    return "\n".join(partes)


def _id_sim(id_sessao: str) -> str:
    """Id interno da sessão da simulação: o formando usa um id só, e cada agente guarda a sua parte."""
    return f"{id_sessao}:simulacao"


def _pergunta_estruturada(conteudo: object, dificuldade: str) -> dict:
    if isinstance(conteudo, RascunhoPergunta):
        dado = conteudo
    else:
        texto = str(conteudo).strip()
        try:
            dado = RascunhoPergunta.model_validate_json(texto)
        except ValidationError:
            dado = RascunhoPergunta(pergunta=texto, dificuldade=dificuldade)
    return dado.model_dump(mode="json")


class Servico:
    def __init__(self, modelo: Union[Model, str], db: SqliteDb, telemetria: bool = False, tentativas_fidelidade: int = 2):
        comum = dict(model=modelo, telemetry=telemetria, retries=3, delay_between_retries=5, exponential_backoff=True)
        self.tentativas_fidelidade = tentativas_fidelidade
        self.db = db
        self._planos: dict = {}      # id_sessao -> (nº de mensagens, plano): evita refazer o plano a cada consulta
        self._sinteses: dict = {}    # id_sessao -> (nº de respostas, síntese)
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
                "Na resposta reorganizada, cada item só pode reescrever palavras do próprio formando. Se ele não disse algo (ação, ferramenta, resultado, revisão, aprovação, ausência de problemas), escreva 'não informado' naquele item. Nunca complete com o que seria plausível.",
                "No feedback, diga o que falta em termos gerais (por exemplo, 'faltou detalhar a ação'), sem citar ferramentas, ações ou resultados específicos que o formando não mencionou. Não escreva comentários entre parênteses na sua fala.",
                "Quando o formando pedir tópicos técnicos a revisar, perguntas para fazer ao entrevistador ou o checklist do dia, use o 'material_f4_f5' do estado da sessão como base: apresente os tópicos na ordem dada, com as perguntas rápidas de cada um (uma por vez, esperando a resposta do formando e comentando-a), e depois as perguntas ao entrevistador e o checklist. Não invente fatos sobre a empresa nem sobre o formando; as perguntas ao entrevistador são só perguntas.",
                "A vaga e o currículo (se houver) estão no estado da sessão; use-os como única fonte de informações sobre o formando. Não atribua a uma experiência atividades de outra.",
                "Nunca escreva exemplos de resposta com fatos, números, ferramentas ou resultados que não estejam no currículo ou no que o formando disse. Se precisar de um modelo, use lacunas como [descreva aqui o resultado] e peça que o formando preencha com o que viveu.",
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
        self.entrevistador = Agent(
            id=ID_AGENTE_ENTREVISTADOR,
            name="Entrevistador",
            db=db,
            description="Conduz uma simulação de entrevista adaptando a dificuldade.",
            instructions=[
                "Você é um entrevistador realista de processos seletivos.",
                "Faça exatamente uma pergunta por vez, em português do Brasil.",
                "Use apenas a vaga, o currículo e a resposta atual do candidato.",
                "Ajuste a dificuldade solicitada: facil = conceitos básicos; media = aplicação prática; dificil = aprofundamento e análise.",
                "Não forneça a resposta, não avalie a resposta do candidato e não revele notas.",
                "Pergunte sobre uma competência relevante da vaga.",
                "Responda com uma pergunta simples, sem títulos, listas ou explicações.",
            ] + REGRAS,
            # Sem histórico nem estado no contexto: o prompt de cada rodada é montado por nós, compacto,
            # para não crescer a cada pergunta (o plano gratuito da Groq limita cada pedido a 8 mil tokens).
            add_session_state_to_context=False,
            add_history_to_context=False,
            output_schema=RascunhoPergunta,
            **comum,
        )
        rubrica = (Path(__file__).resolve().parents[2] / "base_conhecimento" / "rubrica_entrevista.md")
        if not rubrica.exists():
            raise FileNotFoundError(f"Rubrica não encontrada: {rubrica}")
        texto_rubrica = rubrica.read_text(encoding="utf-8")
        self.rubrica = texto_rubrica
        self.avaliador = Agent(
            id=ID_AGENTE_AVALIADOR,
            name="Avaliador da simulação",
            description="Avalia uma resposta usando exclusivamente a pergunta atual e a rubrica.",
            instructions=[
                "Você é um avaliador isolado de uma única resposta.",
                "Use somente a pergunta atual, a resposta atual e a rubrica fornecidas no prompt.",
                "Não use memória de perguntas anteriores, notas anteriores ou qualquer outro contexto.",
                "Avalie somente o conteúdo em relação à competência da pergunta.",
                "Não considere idade, gênero, origem, aparência, sotaque ou atributos pessoais.",
                "Atribua uma nota inteira de 0 a 10.",
                "Escreva feedback breve indicando explicitamente o que manter e o que melhorar.",
            ],
            output_schema=RascunhoAvaliacao,
            **comum,
        )
        self.leitor_vaga = Agent(
            id=ID_AGENTE_LEITOR_VAGA,
            name="Leitor de vagas",
            description="Transforma o texto de uma vaga colado pelo formando em uma vaga estruturada.",
            instructions=[
                "Você recebe o texto de uma vaga de emprego ou estágio.",
                "Extraia somente o que está no texto; não invente título, empresa, cidade, requisitos nem benefícios.",
                "Se o texto não disser a cidade, use 'Não informada'. Se não disser o regime, use presencial; se não disser o nível, use junior.",
                "Em requisitos, marque obrigatorio=true para o que é exigido e false para o que é desejável ou diferencial.",
                "Escreva em português do Brasil.",
            ],
            output_schema=RascunhoVaga,
            **comum,
        )
        self.sintetizador = Agent(
            id=ID_AGENTE_SINTETIZADOR,
            name="Sintetizador do relatório",
            description="Resume pontos fortes, pontos a melhorar e recomendações a partir das avaliações já feitas.",
            instructions=[
                "Você recebe as perguntas, as notas e os feedbacks de uma simulação de entrevista, já calculados.",
                "Use somente esse material; não invente fatos, experiências nem números e não altere nenhuma nota.",
                "Fale apenas de competências da vaga; não considere idade, gênero, origem, aparência ou atributos pessoais.",
                "Escreva em português do Brasil, com frases curtas e tom respeitoso.",
                "pontos_fortes e pontos_melhorar: de 2 a 4 itens curtos cada.",
                "recomendacoes: de 2 a 4 ações práticas de estudo ou treino antes da entrevista.",
                "comentarios: um comentário de uma frase para cada competência listada, usando exatamente o nome dela.",
            ],
            output_schema=RascunhoSintese,
            **comum,
        )

    @staticmethod
    def _rodar(agente: Agent, *args, **kwargs):
        """Executa o agente e transforma a falha do provedor (depois das novas tentativas) em ErroModelo.

        O Agno não lança exceção quando as tentativas se esgotam: devolve a execução com status de erro e a
        mensagem no lugar da resposta. Sem esta checagem, o texto do erro seria tratado como resposta da IA.
        """
        saida = agente.run(*args, **kwargs)
        if saida.status == RunStatus.error:
            raise ErroModelo(str(saida.content or "falha desconhecida do provedor de IA"))
        return saida

    # ------------------------------------------------------------ vaga em texto

    def vaga_do_texto(self, texto: str, id_formando: str) -> VagaAlvo:
        """F1: monta a VagaAlvo a partir do texto colado, conferindo em código que nada foi inventado."""
        problemas: list[str] = []
        for _ in range(self.tentativas_fidelidade):
            entrada = texto if not problemas else texto + "\n\nCorrija estes problemas da versão anterior:\n- " + "\n- ".join(problemas)
            saida = self._rodar(self.leitor_vaga, entrada).content
            rascunho = saida if isinstance(saida, RascunhoVaga) else RascunhoVaga.model_validate_json(str(saida))
            problemas = verificar_vaga(rascunho, texto)
            if not problemas:
                return VagaAlvo.model_validate({
                    "cabecalho": novo_cabecalho(MODULO, id_formando).model_dump(mode="json"),
                    "vaga": {"id_vaga": f"v-{uuid.uuid4().hex[:8]}", **rascunho.model_dump(mode="json")},
                })
        raise ErroFidelidade(problemas)

    def resolver_entrada(self, entrada) -> tuple[VagaAlvo, Optional[Curriculo]]:
        """Devolve a vaga (do JSON ou do texto colado) e o currículo de uma Entrada das rotas."""
        if entrada.vaga_alvo is not None:
            return entrada.vaga_alvo, entrada.curriculo
        id_formando = entrada.id_formando or (entrada.curriculo.cabecalho.id_formando if entrada.curriculo else None)
        if not id_formando:
            raise ValueError("Com vaga_texto, informe id_formando ou envie o currículo.")
        return self.vaga_do_texto(entrada.vaga_texto, id_formando), entrada.curriculo

    # ------------------------------------------------------------- conversação

    def iniciar(self, vaga: VagaAlvo, cv: Optional[Curriculo] = None) -> tuple[str, str]:
        id_sessao = str(uuid.uuid4())
        estado = {"vaga_alvo": vaga.model_dump(mode="json"), "curriculo": cv.model_dump(mode="json") if cv else None}
        saida = self._rodar(self.coach, 
            "Olá! Quero me preparar para esta entrevista. Analise a vaga e liste as perguntas prováveis.",
            session_id=id_sessao, session_state=estado,
        )
        return id_sessao, str(saida.content)

    def conversar(self, id_sessao: str, mensagem: str) -> str:
        estado = self._estado(id_sessao)
        if not pede_material(mensagem):
            return str(self._rodar(self.coach, mensagem, session_id=id_sessao).content)
        # F4/F5: o material calculado em código (topicos.py) entra no estado só nesta rodada, para não pesar
        # no limite de tokens das demais, e sai logo depois.
        vaga = VagaAlvo.model_validate(estado["vaga_alvo"])
        cv = Curriculo.model_validate(estado["curriculo"]) if estado.get("curriculo") else None
        self.coach.update_session_state({"material_f4_f5": texto_para_coach(montar_material(vaga, cv))}, session_id=id_sessao)
        try:
            return str(self._rodar(self.coach, mensagem, session_id=id_sessao).content)
        finally:
            self.coach.update_session_state({"material_f4_f5": None}, session_id=id_sessao)

    def _estado(self, id_sessao: str) -> dict:
        if self.coach.get_session(session_id=id_sessao) is None:
            raise SessaoInexistente(id_sessao)
        estado = self.coach.get_session_state(session_id=id_sessao) or {}
        if "vaga_alvo" not in estado:
            raise SessaoInexistente(id_sessao)
        return estado

    # ------------------------------------------------------ simulação e avaliação

    def iniciar_simulacao(
        self,
        vaga: VagaAlvo,
        cv: Optional[Curriculo] = None,
        numero_perguntas: int = 5,
        id_sessao: Optional[str] = None,
    ) -> tuple[str, str]:
        if numero_perguntas < 1 or numero_perguntas > 20:
            raise ValueError("numero_perguntas deve estar entre 1 e 20")

        id_sessao = id_sessao or str(uuid.uuid4())
        estado = {
            "vaga_alvo": vaga.model_dump(mode="json"),
            "curriculo": cv.model_dump(mode="json") if cv else None,
            "numero_perguntas": numero_perguntas,
            "pergunta_atual": None,
            "dificuldade": "media",
            "perguntas_avaliadas": [],
        }
        prompt = (
            _contexto(vaga, cv)
            + "\n\nInicie uma simulação com uma pergunta de entrevista de dificuldade media."
            + "\nEscolha uma competência relevante da vaga."
        )
        saida = self._rodar(self.entrevistador, 
            prompt,
            session_id=_id_sim(id_sessao),
            session_state=estado,
        )
        atual = _pergunta_estruturada(saida.content, "media")
        atual["dificuldade"] = "media"  # a dificuldade é decidida pelo código, não pelo modelo
        pergunta = atual["pergunta"]
        estado["pergunta_atual"] = atual
        self.entrevistador.update_session_state(estado, session_id=_id_sim(id_sessao))
        return id_sessao, pergunta

    def iniciar_simulacao_da_sessao(self, id_sessao: str, numero_perguntas: int = 5) -> tuple[str, str]:
        """Inicia a simulação na mesma sessão do preparo, reaproveitando a vaga e o currículo dela."""
        estado = self._estado(id_sessao)
        vaga = VagaAlvo.model_validate(estado["vaga_alvo"])
        cv = Curriculo.model_validate(estado["curriculo"]) if estado.get("curriculo") else None
        return self.iniciar_simulacao(vaga, cv, numero_perguntas, id_sessao=id_sessao)

    def _estado_simulacao(self, id_sessao: str) -> dict:
        if self.entrevistador.get_session(session_id=_id_sim(id_sessao)) is None:
            raise SessaoInexistente(id_sessao)
        estado = self.entrevistador.get_session_state(session_id=_id_sim(id_sessao)) or {}
        if "vaga_alvo" not in estado:
            raise SessaoInexistente(id_sessao)
        return estado

    def responder_simulacao(
        self,
        id_sessao: str,
        resposta: str,
    ) -> tuple[str, str | None, bool]:
        if not resposta.strip():
            raise ValueError("A resposta não pode estar vazia.")

        estado = self._estado_simulacao(id_sessao)
        avaliadas = estado.get("perguntas_avaliadas", [])
        if len(avaliadas) >= estado["numero_perguntas"]:
            raise ValueError("A simulação já foi concluída.")

        atual = estado.get("pergunta_atual")
        if not atual:
            raise ValueError("A simulação não possui uma pergunta atual.")

        vaga = VagaAlvo.model_validate(estado["vaga_alvo"])
        cv = Curriculo.model_validate(estado["curriculo"]) if estado.get("curriculo") else None
        prompt_avaliacao = (
            "Rubrica:\n"
            + self.rubrica
            + "\n\nPergunta atual:\n"
            + atual["pergunta"]
            + "\nCompetência:\n"
            + atual["competencia"]
            + "\nTipo:\n"
            + atual["tipo"]
            + "\nResposta do formando:\n"
            + resposta
        )
        saida = self._rodar(self.avaliador, prompt_avaliacao)
        rascunho = saida.content
        if not isinstance(rascunho, RascunhoAvaliacao):
            rascunho = RascunhoAvaliacao.model_validate_json(str(rascunho))

        usadas = {_simples(a["competencia"]): a["competencia"] for a in avaliadas}
        competencia = usadas.get(_simples(atual["competencia"]), atual["competencia"])
        pergunta_avaliada = PerguntaAvaliada(
            pergunta=atual["pergunta"],
            tipo=atual["tipo"],
            competencia=competencia,
            resposta=resposta,
            nota=rascunho.nota,
            feedback=rascunho.feedback,
        )
        avaliadas.append(pergunta_avaliada.model_dump(mode="json"))

        dificuldade = proxima_dificuldade(atual["dificuldade"], rascunho.nota)
        concluida = len(avaliadas) >= estado["numero_perguntas"]
        proxima_pergunta = None
        if not concluida:
            ja_feitas = "\n".join(f"- {a['pergunta']}" for a in avaliadas)
            prompt = (
                _contexto(vaga, cv)
                + "\n\nPerguntas já feitas (não repita nem reformule):\n"
                + ja_feitas
                + "\n\nResposta anterior do formando:\n"
                + resposta
                + "\nDificuldade da próxima pergunta: "
                + dificuldade
                + "\nFaça a próxima pergunta da simulação, sobre uma competência ainda não explorada."
            )
            saida = self._rodar(self.entrevistador, prompt, session_id=_id_sim(id_sessao))
            atual = _pergunta_estruturada(saida.content, dificuldade)
            atual["dificuldade"] = dificuldade  # decidida pelo código
            proxima_pergunta = atual["pergunta"]

        estado.update({
            "dificuldade": dificuldade,
            "perguntas_avaliadas": avaliadas,
            "pergunta_atual": None if concluida else atual,
        })
        self.entrevistador.update_session_state(estado, session_id=_id_sim(id_sessao))
        resultado = f"Nota: {rascunho.nota}/10\nFeedback: {rascunho.feedback}"
        return resultado, proxima_pergunta, concluida

    def relatorio_simulacao(self, id_sessao: str) -> RelatorioEntrevista:
        estado = self._estado_simulacao(id_sessao)
        avaliadas = estado.get("perguntas_avaliadas", [])
        perguntas = [
            PerguntaAvaliada.model_validate(item)
            for item in avaliadas
        ]
        if not perguntas:
            raise ValueError("Nenhuma pergunta foi respondida ainda; não há relatório.")
        notas = notas_por_competencia(perguntas)
        vaga = VagaAlvo.model_validate(estado["vaga_alvo"])
        sintese = self._sintese(id_sessao, perguntas, notas)
        comentarios = {c.competencia: c.comentario for c in sintese.comentarios}
        for n in notas:
            n.comentario = comentarios.get(n.competencia, "")
        return RelatorioEntrevista(
            cabecalho=novo_cabecalho(MODULO, vaga.cabecalho.id_formando),
            id_vaga=vaga.vaga.id_vaga,
            perguntas=perguntas,
            notas_competencia=notas,
            nota_geral=nota_geral(notas),
            pontos_fortes=sintese.pontos_fortes,
            pontos_melhorar=sintese.pontos_melhorar,
            recomendacoes=sintese.recomendacoes,
        )

    def _sintese(self, id_sessao: str, perguntas: list, notas: list) -> RascunhoSintese:
        """Texto do relatório escrito pela IA; guardado até chegar uma nova resposta. Se falhar, o relatório sai sem ele."""
        guardada = self._sinteses.get(id_sessao)
        if guardada and guardada[0] == len(perguntas):
            return guardada[1]
        material = {
            "notas_por_competencia": [{"competencia": n.competencia, "nota": n.nota} for n in notas],
            "perguntas": [
                {"competencia": p.competencia, "nota": p.nota, "feedback": p.feedback} for p in perguntas
            ],
        }
        try:
            saida = self._rodar(self.sintetizador, json.dumps(material, ensure_ascii=False)).content
            sintese = saida if isinstance(saida, RascunhoSintese) else RascunhoSintese.model_validate_json(str(saida))
        except Exception:
            return RascunhoSintese()
        self._sinteses[id_sessao] = (len(perguntas), sintese)
        return sintese

    def historico_simulacao(self, id_sessao: str) -> list[dict]:
        estado = self._estado_simulacao(id_sessao)
        return [
            PerguntaAvaliada.model_validate(item).model_dump(mode="json")
            for item in estado.get("perguntas_avaliadas", [])
        ]

    def listar_sessoes_simulacao(self) -> list[dict]:
        """Lista sessões persistidas do agente entrevistador para permitir retomada."""
        sessoes = self.db.get_sessions(
            component_id=ID_AGENTE_ENTREVISTADOR,
            sort_by="created_at",
            sort_order="desc",
            limit=100,
        )
        if isinstance(sessoes, tuple):
            sessoes = sessoes[0]
        resultado = []
        for sessao in sessoes:
            if isinstance(sessao, dict):
                resultado.append({
                    "id_sessao": (sessao.get("session_id") or "").removesuffix(":simulacao"),
                    "estado": sessao.get("session_state") or {},
                })
            else:
                resultado.append({
                    "id_sessao": (getattr(sessao, "session_id", None) or "").removesuffix(":simulacao"),
                    "estado": getattr(sessao, "session_state", None) or {},
                })
        return resultado

    # --------------------------------------------------------------- resultado

    def resultado(self, id_sessao: str) -> dict:
        """Saídas do contrato da sessão: o plano (se houve preparo) e o relatório (se houve simulação respondida)."""
        saidas: dict = {}
        try:
            self._estado(id_sessao)
            saidas["plano_preparacao_entrevista"] = self.plano(id_sessao)
        except SessaoInexistente:
            pass
        try:
            saidas["relatorio_entrevista"] = self.relatorio_simulacao(id_sessao)
        except SessaoInexistente:
            pass
        except ValueError:
            if not saidas:
                raise
        if not saidas:
            raise SessaoInexistente(id_sessao)
        return saidas

    # ------------------------------------------------------------------- plano

    @staticmethod
    def _completar(rascunho: RascunhoPlano, vaga: VagaAlvo, cv: Optional[Curriculo]) -> RascunhoPlano:
        """F4/F5: junta o que o modelo escreveu com tópicos, perguntas ao entrevistador e checklist calculados em código."""
        topicos, perguntas, checklist = completar_listas(
            vaga, cv, rascunho.topicos_revisao, rascunho.perguntas_ao_entrevistador, rascunho.checklist
        )
        return rascunho.model_copy(update={"topicos_revisao": topicos, "perguntas_ao_entrevistador": perguntas, "checklist": checklist})

    def plano(self, id_sessao: str) -> PlanoPreparacaoEntrevista:
        estado = self._estado(id_sessao)
        vaga = VagaAlvo.model_validate(estado["vaga_alvo"])
        cv = Curriculo.model_validate(estado["curriculo"]) if estado.get("curriculo") else None
        mensagens = [m for m in self.coach.get_chat_history(session_id=id_sessao) if m.role in ("user", "assistant") and m.content]
        guardado = self._planos.get(id_sessao)
        if guardado and guardado[0] == len(mensagens):
            return guardado[1]
        conversa = [{"papel": m.role, "texto": m.content} for m in mensagens]
        fala_formando = "\n".join(str(m.content) for m in mensagens if m.role == "user")
        prompt = _contexto(vaga, cv) + "\n\nConversa (JSON):\n" + json.dumps(conversa, ensure_ascii=False)

        problemas: list[str] = []
        for _ in range(self.tentativas_fidelidade):
            entrada = prompt if not problemas else prompt + "\n\nCorrija estes problemas da versão anterior:\n- " + "\n- ".join(problemas)
            rascunho = self._rodar(self.extrator, entrada).content
            if not isinstance(rascunho, RascunhoPlano):
                rascunho = RascunhoPlano.model_validate_json(str(rascunho))
            problemas = verificar_plano(rascunho, fala_formando, cv)
            if not problemas:
                rascunho = self._completar(rascunho, vaga, cv)
                plano = PlanoPreparacaoEntrevista(
                    cabecalho=novo_cabecalho(MODULO, vaga.cabecalho.id_formando),
                    id_vaga=vaga.vaga.id_vaga, **rascunho.model_dump(),
                )
                self._planos[id_sessao] = (len(mensagens), plano)
                return plano
        # O modelo insistiu em inventar: em vez de travar o plano, apaga a resposta inventada das perguntas
        # que o formando não trabalhou (a pergunta fica no plano, sem resposta) e confere de novo.
        rascunho = limpar_nao_fieis(rascunho, fala_formando, cv)
        if verificar_plano(rascunho, fala_formando, cv):
            raise ErroFidelidade(problemas)
        rascunho = self._completar(rascunho, vaga, cv)
        plano = PlanoPreparacaoEntrevista(
            cabecalho=novo_cabecalho(MODULO, vaga.cabecalho.id_formando),
            id_vaga=vaga.vaga.id_vaga, **rascunho.model_dump(),
        )
        self._planos[id_sessao] = (len(mensagens), plano)
        return plano
