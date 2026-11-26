"""Modelos próprios do módulo (os documentos do contrato vêm de carreira_contratos)."""

import unicodedata
from typing import Optional

from pydantic import BaseModel, Field, field_validator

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


class RascunhoAvaliacao(BaseModel):
    """Avaliação estruturada de uma única resposta da simulação."""

    nota: int = Field(ge=0, le=10)
    feedback: str


def _simples(texto: str) -> str:
    """Minúsculas e sem acentos, para comparar textos livres devolvidos pelo modelo."""
    base = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return base.strip().lower().replace(" ", "_")


_TIPOS = {
    "tecnica": "tecnica", "tecnico": "tecnica",
    "comportamental": "comportamental",
    "situacional": "situacional",
    "sobre_empresa": "sobre_empresa", "empresa": "sobre_empresa", "sobre_a_empresa": "sobre_empresa",
    "sobre_a_vaga": "sobre_empresa", "vaga": "sobre_empresa", "empresa_vaga": "sobre_empresa",
}
_NIVEIS = {"facil": "facil", "media": "media", "medio": "media", "dificil": "dificil"}


class RascunhoPergunta(BaseModel):
    """Pergunta estruturada produzida pelo agente entrevistador."""

    pergunta: str
    tipo: str = "tecnica"
    competencia: str = "Competência da vaga"
    dificuldade: Optional[str] = None

    @field_validator("tipo", mode="before")
    @classmethod
    def _tipo(cls, v):
        return _TIPOS.get(_simples(v), "tecnica")

    @field_validator("dificuldade", mode="before")
    @classmethod
    def _dificuldade(cls, v):
        return _NIVEIS.get(_simples(v)) if v else None

    @field_validator("competencia", mode="before")
    @classmethod
    def _competencia(cls, v):
        return " ".join(str(v).split()) or "Competência da vaga"


class ComentarioCompetencia(BaseModel):
    competencia: str
    comentario: str


class RascunhoSintese(BaseModel):
    """Síntese escrita pelo modelo a partir das notas e dos feedbacks já calculados (sem números novos)."""

    pontos_fortes: list[str] = Field(default_factory=list)
    pontos_melhorar: list[str] = Field(default_factory=list)
    recomendacoes: list[str] = Field(default_factory=list)
    comentarios: list[ComentarioCompetencia] = Field(default_factory=list)


class IniciarSimulacao(BaseModel):
    vaga_alvo: VagaAlvo
    curriculo: Optional[Curriculo] = None
    numero_perguntas: int = Field(default=5, ge=1, le=20)


class IniciarSimulacaoDaSessao(BaseModel):
    numero_perguntas: int = Field(default=5, ge=1, le=20)


class RespostaSimulacao(BaseModel):
    resposta: str
