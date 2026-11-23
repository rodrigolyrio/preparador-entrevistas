"""Cálculos objetivos da avaliação, feitos em código (o modelo de linguagem não calcula notas).

Regras da rubrica do kit: a nota por competência é a média das notas das perguntas daquela
competência, e a nota geral é a média das notas por competência.
"""

from collections import defaultdict
from statistics import mean

from carreira_contratos import NotaCompetencia, PerguntaAvaliada

NIVEIS = ("facil", "media", "dificil")


def notas_por_competencia(perguntas: list[PerguntaAvaliada]) -> list[NotaCompetencia]:
    """Média das notas das perguntas de cada competência, na ordem em que aparecem."""
    grupos: dict[str, list[int]] = defaultdict(list)
    for p in perguntas:
        grupos[p.competencia].append(p.nota)
    return [NotaCompetencia(competencia=c, nota=round(mean(v), 1)) for c, v in grupos.items()]


def nota_geral(notas: list[NotaCompetencia]) -> float:
    """Média das notas por competência (0 se não houver nenhuma)."""
    return round(mean(n.nota for n in notas), 1) if notas else 0.0


def proxima_dificuldade(atual: str, ultima_nota: int) -> str:
    """Ajusta a dificuldade da próxima pergunta: sobe com nota >= 8, desce com nota <= 4."""
    if atual not in NIVEIS:
        raise ValueError(f"dificuldade desconhecida: {atual}")
    i = NIVEIS.index(atual)
    if ultima_nota >= 8:
        i = min(i + 1, len(NIVEIS) - 1)
    elif ultima_nota <= 4:
        i = max(i - 1, 0)
    return NIVEIS[i]
