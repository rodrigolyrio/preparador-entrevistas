"""Verificações determinísticas, feitas em código, de que o plano não inventa experiências do formando."""

import re
import unicodedata

from carreira_contratos import Curriculo

from .modelos import RascunhoPlano

LIMIAR_COBERTURA = 0.6  # fração mínima das palavras de uma resposta que precisa vir do formando ou do currículo


def _tokens(texto: str, minimo: int = 4) -> set[str]:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return {t for t in re.findall(r"[a-z0-9]+", sem_acento) if len(t) >= minimo}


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
