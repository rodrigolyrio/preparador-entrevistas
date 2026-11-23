import pytest

from carreira_contratos import PerguntaAvaliada, RelatorioEntrevista, carregar

from preparador_entrevistas.notas import nota_geral, notas_por_competencia, proxima_dificuldade
import os
from pathlib import Path

# Defina KIT_CAMINHO com a pasta do kit para rodar o teste que compara com o exemplo do kit.
KIT = Path(os.getenv("KIT_CAMINHO", "kit-ecossistema"))


def pergunta(comp, nota):
    return PerguntaAvaliada(pergunta="?", tipo="tecnica", competencia=comp, resposta="r", nota=nota, feedback="f")


def test_media_por_competencia_e_geral():
    perguntas = [pergunta("SQL", 8), pergunta("SQL", 10), pergunta("Power BI", 4)]
    notas = notas_por_competencia(perguntas)
    assert [(n.competencia, n.nota) for n in notas] == [("SQL", 9.0), ("Power BI", 4.0)]
    assert nota_geral(notas) == 6.5


def test_nota_geral_sem_notas():
    assert nota_geral([]) == 0.0


@pytest.mark.skipif(not (KIT / "exemplos").exists(), reason="KIT_CAMINHO não definido")
def test_reproduz_o_exemplo_do_kit():
    r = carregar(KIT / "exemplos" / "f01" / "relatorio_entrevista.json", RelatorioEntrevista)
    notas = notas_por_competencia(r.perguntas)
    assert {n.competencia: n.nota for n in notas} == {n.competencia: n.nota for n in r.notas_competencia}
    assert nota_geral(notas) == r.nota_geral


@pytest.mark.parametrize("atual,nota,esperado", [
    ("media", 9, "dificil"), ("dificil", 10, "dificil"),
    ("media", 3, "facil"), ("facil", 0, "facil"), ("media", 6, "media"),
])
def test_proxima_dificuldade(atual, nota, esperado):
    assert proxima_dificuldade(atual, nota) == esperado


def test_dificuldade_invalida():
    with pytest.raises(ValueError):
        proxima_dificuldade("impossivel", 5)
