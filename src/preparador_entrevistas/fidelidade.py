"""Verificações determinísticas, feitas em código, de que o plano não inventa experiências do formando."""

import re
import unicodedata

from carreira_contratos import Curriculo

from .modelos import RascunhoPlano, RascunhoVaga

LIMIAR_COBERTURA = 0.6  # fração mínima das palavras de uma resposta que precisa vir do formando ou do currículo


def _tokens(texto: str, minimo: int = 4) -> set[str]:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return {t for t in re.findall(r"[a-z0-9]+", sem_acento) if len(t) >= minimo}


def _radicais(texto: str, minimo: int = 4) -> set[str]:
    """Primeiras 5 letras de cada palavra, para "básico" e "básicos" (ou "conhecimento" e "conhecimentos") contarem como iguais."""
    return {t[:5] for t in _tokens(texto, minimo)}


def texto_do_curriculo(cv: Curriculo | None) -> str:
    return cv.model_dump_json(exclude={"cabecalho"}) if cv else ""


def verificar_plano(rascunho: RascunhoPlano, fala_formando: str, cv: Curriculo | None = None) -> list[str]:
    """Devolve os problemas encontrados; lista vazia significa plano fiel ao que o formando disse e ao currículo."""
    problemas = []
    if not rascunho.perguntas:
        problemas.append("O plano não tem nenhuma pergunta.")
    fonte = _tokens(fala_formando) | _tokens(texto_do_curriculo(cv))
    for p in rascunho.perguntas:
        if not p.resposta_formando:
            continue
        palavras = _tokens(p.resposta_formando)
        if palavras and len(palavras & fonte) / len(palavras) < LIMIAR_COBERTURA:
            problemas.append(f"A resposta da pergunta \"{p.pergunta}\" contém informações que o formando não relatou nem constam no currículo.")
    return problemas


def limpar_nao_fieis(rascunho: RascunhoPlano, fala_formando: str, cv: Curriculo | None = None) -> RascunhoPlano:
    """Apaga resposta e feedback das perguntas cuja resposta não vem do formando nem do currículo.

    Usado quando o modelo insiste em inventar: a pergunta continua no plano, só sem a resposta inventada.
    """
    fonte = _tokens(fala_formando) | _tokens(texto_do_curriculo(cv))
    for p in rascunho.perguntas:
        if not p.resposta_formando:
            continue
        palavras = _tokens(p.resposta_formando)
        if palavras and len(palavras & fonte) / len(palavras) < LIMIAR_COBERTURA:
            p.resposta_formando = None
            p.feedback = None
    return rascunho


def verificar_vaga(rascunho: RascunhoVaga, texto: str) -> list[str]:
    """A vaga extraída só pode conter o que está no texto colado (título, empresa e requisitos).

    Compara os radicais das palavras: o modelo pode escrever "básico" onde o texto diz "básicos" sem inventar nada.
    """
    fonte = _radicais(texto, 2)
    problemas = []
    for rotulo, valor in (("título", rascunho.titulo), ("empresa", rascunho.empresa)):
        palavras = _radicais(valor, 2)
        if palavras and len(palavras & fonte) / len(palavras) < LIMIAR_COBERTURA:
            problemas.append(f"O {rotulo} \"{valor}\" não consta no texto da vaga.")
    for r in rascunho.requisitos:
        palavras = _radicais(r.descricao, 3)
        if palavras and len(palavras & fonte) / len(palavras) < LIMIAR_COBERTURA:
            problemas.append(f"O requisito \"{r.descricao}\" não consta no texto da vaga.")
    return problemas
