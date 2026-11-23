"""Métricas do módulo calculadas em código, usadas na avaliação experimental."""

from carreira_contratos import PlanoPreparacaoEntrevista, VagaAlvo

from .fidelidade import _tokens


def cobertura_requisitos(plano: PlanoPreparacaoEntrevista, vaga: VagaAlvo) -> float:
    """Fração dos requisitos da vaga citados em alguma pergunta ou tópico de revisão do plano (1.0 se a vaga não tem requisitos)."""
    requisitos = vaga.vaga.requisitos
    if not requisitos:
        return 1.0
    textos = [f"{p.pergunta} {p.competencia} {p.o_que_se_avalia}" for p in plano.perguntas] + plano.topicos_revisao
    alvo = set().union(*(_tokens(t, 2) for t in textos)) if textos else set()
    cobertos = sum(1 for r in requisitos if _tokens(r.habilidade, 2) and _tokens(r.habilidade, 2) <= alvo)
    return round(cobertos / len(requisitos), 2)
