"""Modelos próprios do módulo (os documentos do contrato vêm de carreira_contratos)."""

from typing import Optional

from pydantic import BaseModel, Field

from carreira_contratos import Curriculo, PerguntaPreparo, VagaAlvo


class RascunhoPlano(BaseModel):
    """Saída estruturada pedida ao modelo de linguagem para montar o PlanoPreparacaoEntrevista (sem cabeçalho)."""

    perguntas: list[PerguntaPreparo] = Field(description="Perguntas prováveis, com a preparação de cada uma.")
    topicos_revisao: list[str] = Field(default_factory=list, description="Tópicos técnicos a revisar.")
    perguntas_ao_entrevistador: list[str] = Field(default_factory=list, description="Perguntas que o formando pode fazer ao entrevistador.")
    checklist: list[str] = Field(default_factory=list, description="Lista de verificação para o dia da entrevista.")


class Entrada(BaseModel):
    """Corpo das rotas do contrato: a vaga-alvo e, opcionalmente, o currículo."""

    vaga_alvo: VagaAlvo
    curriculo: Optional[Curriculo] = None


class SessaoIniciada(BaseModel):
    id_sessao: str
    mensagem: str
