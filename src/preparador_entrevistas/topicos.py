"""F4 e F5 calculadas em código: tópicos técnicos a revisar (com perguntas rápidas), perguntas para o
formando fazer ao entrevistador e checklist do dia da entrevista.

Princípios (enunciado geral, seção 3.3):
- Cálculo em código: a escolha e a ordem dos tópicos vêm da comparação entre os requisitos da vaga e o
  currículo; o modelo de linguagem só conversa e redige em cima deste material.
- Fidelidade: nada é afirmado sobre o formando além do que está no currículo (níveis e nomes de projetos).
  Sem currículo, nada é presumido. As perguntas ao entrevistador são só perguntas, sem fatos sobre a empresa
  além dos que estão na vaga.

O módulo não depende do Agno nem do pacote de contratos: aceita objetos Pydantic (com model_dump) ou dicts.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

CAMINHO_BANCO = Path(__file__).resolve().parents[2] / "base_conhecimento" / "banco_perguntas.json"

NIVEIS = {"nenhum": 0, "basico": 1, "intermediario": 2, "avancado": 3, "fluente": 3}
IDIOMAS = {"ingles", "espanhol", "frances", "alemao", "italiano", "mandarim", "libras"}
COMPORTAMENTAIS = {
    "comunicacao", "trabalho em equipe", "lideranca", "proatividade", "organizacao", "colaboracao",
    "resolucao de problemas", "adaptabilidade", "criatividade", "gestao de tempo", "pensamento critico", "empatia",
}
GATILHOS_MATERIAL = (
    "topico", "revisar", "pergunta rapida", "perguntas rapidas", "checklist", "lista de verificacao",
    "ao entrevistador", "para o entrevistador", "pro entrevistador", "perguntas para fazer",
    "dia da entrevista", "tecnicos",
)


def normalizar(texto: Any) -> str:
    """Minúsculas, sem acentos e com espaços simples, para comparar textos livres."""
    base = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(base.lower().split())


def _tem_termo(texto_normalizado: str, termo: str) -> bool:
    """Termo como palavra inteira (evita 'ml' dentro de 'html')."""
    return re.search(rf"(?<![a-z0-9]){re.escape(termo)}(?![a-z0-9])", texto_normalizado) is not None


def contem_termo(texto: Any, termo: str) -> bool:
    """O termo aparece no texto como palavra (ou frase) inteira, ignorando maiúsculas e acentos."""
    return _tem_termo(normalizar(texto), normalizar(termo))


def contem_trecho(texto: Any, trecho: str) -> bool:
    """O trecho aparece em qualquer parte do texto (aceita prefixos, como 'invent'), ignorando maiúsculas e acentos."""
    return normalizar(trecho) in normalizar(texto)


def _dados(obj: Any) -> dict:
    if obj is None:
        return {}
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    return dict(obj)


def _vaga(obj: Any) -> dict:
    d = _dados(obj)
    interna = d.get("vaga")
    return interna if isinstance(interna, dict) else d


# ----------------------------------------------------------------------------- banco

@lru_cache(maxsize=4)
def _carregar(caminho: str) -> dict:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def carregar_banco(caminho: Optional[Path] = None) -> dict:
    """Lê o banco de perguntas (base_conhecimento/banco_perguntas.json)."""
    caminho = Path(caminho) if caminho else CAMINHO_BANCO
    if not caminho.exists():
        raise FileNotFoundError(f"Banco de perguntas não encontrado: {caminho}")
    return _carregar(str(caminho))


def achar_entrada(habilidade: str, banco: Optional[dict] = None) -> Optional[dict]:
    """Entrada do banco para a habilidade: nome igual, depois apelido igual, depois o maior apelido contido."""
    banco = banco or carregar_banco()
    alvo = normalizar(habilidade)
    for e in banco["habilidades"]:
        if normalizar(e["habilidade"]) == alvo:
            return e
    for e in banco["habilidades"]:
        if alvo in {normalizar(a) for a in e["aliases"]}:
            return e
    melhor, tamanho = None, 0
    for e in banco["habilidades"]:
        for termo in [normalizar(e["habilidade"])] + [normalizar(a) for a in e["aliases"]]:
            if len(termo) > tamanho and _tem_termo(alvo, termo):
                melhor, tamanho = e, len(termo)
    return melhor


def termos_habilidade(habilidade: str, banco: Optional[dict] = None) -> list[str]:
    """Termos normalizados que indicam a habilidade em um texto (usado na cobertura dos requisitos)."""
    entrada = achar_entrada(habilidade, banco)
    if entrada is None:
        return [normalizar(habilidade)]
    return [normalizar(entrada["habilidade"])] + [normalizar(a) for a in entrada["aliases"]]


def _chave(habilidade: str, banco: dict) -> str:
    entrada = achar_entrada(habilidade, banco)
    return normalizar(entrada["habilidade"]) if entrada else normalizar(habilidade)


def cobertura_obrigatorios(vaga: Any, perguntas: list[dict]) -> tuple[float, list[str]]:
    """Fração dos requisitos obrigatórios que aparecem em alguma pergunta (competência, pergunta ou o que se avalia)."""
    banco = carregar_banco()
    obrigatorios = [r["habilidade"] for r in _vaga(vaga).get("requisitos", []) if r.get("obrigatorio", True)]
    if not obrigatorios:
        return 1.0, []
    textos = [normalizar(" ".join(str(p.get(c, "")) for c in ("competencia", "pergunta", "o_que_se_avalia"))) for p in perguntas]
    faltando = [h for h in obrigatorios if not any(_tem_termo(t, termo) for t in textos for termo in termos_habilidade(h, banco))]
    return (len(obrigatorios) - len(faltando)) / len(obrigatorios), faltando


# ------------------------------------------------------------------------- material

@dataclass
class Topico:
    habilidade: str
    titulo: str
    motivo: str                     # "lacuna" (currículo abaixo do pedido) ou "reforco"
    obrigatorio: bool
    nivel_minimo: Optional[str]
    nivel_atual: Optional[str]      # None quando não há currículo
    perguntas_rapidas: list[dict] = field(default_factory=list)


@dataclass
class MaterialRevisao:
    topicos: list[Topico]
    perguntas_ao_entrevistador: list[str]
    checklist: list[str]

    def topicos_revisao(self) -> list[str]:
        return [t.titulo for t in self.topicos]


def _nome_nivel(valor: int) -> str:
    return {0: "nenhum", 1: "basico", 2: "intermediario", 3: "avancado"}[valor]


def _nivel_no_curriculo(cv: dict, habilidade: str, banco: dict) -> int:
    """Nível declarado no currículo (habilidades e idiomas); 0 se não consta. Nada é inferido de tecnologias citadas."""
    chave = _chave(habilidade, banco)
    melhor = 0
    for h in cv.get("habilidades", []):
        if _chave(h.get("nome", ""), banco) == chave:
            melhor = max(melhor, NIVEIS.get(h.get("nivel"), 0))
    for i in cv.get("idiomas", []):
        if normalizar(i.get("idioma", "")) == chave:
            melhor = max(melhor, NIVEIS.get(i.get("nivel"), 0))
    return melhor


def _requisitos(vaga: dict, banco: dict) -> list[dict]:
    """Requisitos sem repetição (por habilidade); se um aparece obrigatório e desejável, vale o obrigatório."""
    vistos: dict[str, dict] = {}
    for r in vaga.get("requisitos", []):
        chave = _chave(r["habilidade"], banco)
        if chave not in vistos:
            vistos[chave] = {**r, "obrigatorio": r.get("obrigatorio", True)}
        elif r.get("obrigatorio", True):
            vistos[chave]["obrigatorio"] = True
    return list(vistos.values())


def _perguntas_rapidas(habilidade: str, nivel_minimo: Optional[str], banco: dict, quantidade: int) -> list[dict]:
    alvo = NIVEIS.get(nivel_minimo or "basico", 1)
    entrada = achar_entrada(habilidade, banco)
    if entrada is None:
        return [
            {"nivel": "basico", "pergunta": f"Explique com suas palavras o que é {habilidade} e em que situação você o usaria.", "resposta_referencia": None},
            {"nivel": "intermediario", "pergunta": f"Qual o erro mais comum ao usar {habilidade} e como evitá-lo?", "resposta_referencia": None},
        ][:quantidade]
    ordenadas = sorted(entrada["perguntas"], key=lambda p: (abs(NIVEIS[p["nivel"]] - alvo), NIVEIS[p["nivel"]]))
    return [dict(p) for p in ordenadas[:quantidade]]


def _minuscula(texto: str) -> str:
    texto = texto.strip().rstrip(".")
    return texto[:1].lower() + texto[1:]


def _topicos(vaga: dict, cv: Optional[dict], banco: dict, maximo: int, por_topico: int) -> list[Topico]:
    candidatos = []
    for indice, r in enumerate(_requisitos(vaga, banco)):
        chave = _chave(r["habilidade"], banco)
        if chave in IDIOMAS or chave in COMPORTAMENTAIS:
            continue  # idiomas e competências comportamentais não são tópicos técnicos
        minimo = NIVEIS.get(r.get("nivel_minimo") or "basico", 1)
        atual = _nivel_no_curriculo(cv, r["habilidade"], banco) if cv is not None else None
        lacuna = atual is not None and atual < minimo
        grupo = (0 if lacuna else 1) if r["obrigatorio"] else (2 if lacuna else 3)
        candidatos.append((grupo, indice, r, lacuna, atual))
    candidatos.sort(key=lambda c: (c[0], c[1]))
    topicos = []
    for _, _, r, lacuna, atual in candidatos[:maximo]:
        entrada = achar_entrada(r["habilidade"], banco)
        complemento = entrada["topico_revisao"] if entrada else "fundamentos exigidos pela vaga"
        topicos.append(Topico(
            habilidade=r["habilidade"],
            titulo=f"{r['habilidade']}: {complemento}",
            motivo="lacuna" if lacuna else "reforco",
            obrigatorio=r["obrigatorio"],
            nivel_minimo=r.get("nivel_minimo"),
            nivel_atual=None if atual is None else _nome_nivel(atual),
            perguntas_rapidas=_perguntas_rapidas(r["habilidade"], r.get("nivel_minimo"), banco, por_topico),
        ))
    return topicos


def _perguntas_entrevistador(vaga: dict) -> list[str]:
    empresa = vaga.get("empresa", "empresa")
    perguntas = [f"O que a {empresa} espera de quem ocupa esta vaga nos primeiros três meses?"]
    for resp in vaga.get("responsabilidades", [])[:2]:
        perguntas.append(f'Como é, no dia a dia, a atividade de "{_minuscula(resp)}"?')
    perguntas.append({
        "remoto": "Como a equipe se comunica e acompanha o trabalho à distância?",
        "hibrido": "Como funciona a divisão entre os dias presenciais e remotos na equipe?",
    }.get(vaga.get("regime"), "Como é a rotina presencial da equipe, incluindo horários e flexibilidade?"))
    if vaga.get("nivel") in ("pleno", "senior"):
        perguntas.append("Qual o nível de autonomia esperado e como são tomadas as decisões técnicas na equipe?")
    else:
        perguntas.append("Como funciona o acompanhamento e o feedback para quem está começando na equipe?")
    perguntas.append("Quais são os próximos passos do processo seletivo e os prazos?")
    return perguntas


def _checklist(vaga: dict, cv: Optional[dict], topicos: list[Topico], banco: dict) -> list[str]:
    titulo, empresa, cidade = vaga.get("titulo", "a vaga"), vaga.get("empresa", "a empresa"), vaga.get("cidade", "")
    requisitos = _requisitos(vaga, banco)
    obrigatorios = [r["habilidade"] for r in requisitos if r["obrigatorio"]]
    itens = [
        f"Reler a vaga de {titulo} na {empresa} e os requisitos obrigatórios: {', '.join(obrigatorios)}."
        if obrigatorios else f"Reler a vaga de {titulo} na {empresa} e os requisitos.",
    ]
    nomes = []
    if cv:
        nomes = [p["nome"] for p in cv.get("projetos", [])][:3] + [e["cargo"] for e in cv.get("experiencias", [])][:2]
    itens.append(
        f"Revisar os projetos e experiências do currículo que você pode citar: {', '.join(nomes)}." if nomes
        else "Separar de 2 a 3 experiências suas (projetos, monitorias, estágios ou cursos) para usar nas respostas."
    )
    itens.append("Ensaiar em voz alta, com a estrutura situação, tarefa, ação e resultado, ao menos duas respostas comportamentais.")
    if topicos:
        itens.append(f"Revisar os tópicos técnicos: {', '.join(t.habilidade for t in topicos)}.")
    itens.append(f"Pesquisar o site e as redes da {empresa} para entender o ramo e o que a empresa faz.")
    itens.append("Escolher de 2 a 3 perguntas para fazer ao entrevistador.")
    regime = vaga.get("regime")
    if regime == "remoto":
        itens.append("Testar câmera, microfone e conexão de internet antes da entrevista e escolher um local silencioso.")
    elif regime == "hibrido":
        itens.append(
            "Confirmar com a empresa se a entrevista será online ou presencial; se for online, testar câmera, microfone e conexão; "
            f"se for presencial, planejar o trajeto até {cidade}."
        )
    else:
        itens.append(f"Planejar o trajeto até {cidade} e chegar com 15 minutos de antecedência.")
    idiomas = [r["habilidade"] for r in requisitos if _chave(r["habilidade"], banco) in IDIOMAS]
    if idiomas:
        itens.append(f"Revisar vocabulário técnico em {idiomas[0]}, porque a vaga menciona o idioma.")
    itens.append("Ter à mão caderno e caneta para anotar as perguntas e os próximos passos.")
    return itens


def montar_material(
    vaga: Any,
    cv: Any = None,
    banco: Optional[dict] = None,
    max_topicos: int = 6,
    perguntas_por_topico: int = 2,
) -> MaterialRevisao:
    """F4 e F5 a partir da vaga (VagaAlvo ou Vaga) e do currículo opcional."""
    banco = banco or carregar_banco()
    v = _vaga(vaga)
    c = _dados(cv) if cv is not None else None
    topicos = _topicos(v, c, banco, max_topicos, perguntas_por_topico)
    return MaterialRevisao(
        topicos=topicos,
        perguntas_ao_entrevistador=_perguntas_entrevistador(v),
        checklist=_checklist(v, c, topicos, banco),
    )


# ------------------------------------------------------------------ uso no serviço

def pede_material(mensagem: str) -> bool:
    """Detecta se a mensagem do formando pede tópicos, perguntas ao entrevistador ou checklist (F4/F5)."""
    texto = normalizar(mensagem)
    return any(g in texto for g in GATILHOS_MATERIAL)


def texto_para_coach(material: MaterialRevisao, com_referencia: bool = False) -> str:
    """Texto compacto com o material, para o coach usar como base da conversa.

    Sem as respostas de referência ocupa cerca de 650 tokens; com elas, cerca de 1.100 (o plano gratuito da
    Groq limita cada pedido a 8 mil tokens, por isso o padrão é sem).
    """
    linhas = ["TÓPICOS A REVISAR (em ordem de prioridade; 'lacuna' = o currículo está abaixo do pedido pela vaga):"]
    for i, t in enumerate(material.topicos, 1):
        linhas.append(f"{i}. {t.titulo} [{t.motivo}]")
        for p in t.perguntas_rapidas:
            ref = f" (referência: {p['resposta_referencia']})" if com_referencia and p.get("resposta_referencia") else ""
            linhas.append(f"   - {p['pergunta']}{ref}")
    linhas.append("PERGUNTAS PARA O FORMANDO FAZER AO ENTREVISTADOR:")
    linhas += [f"- {p}" for p in material.perguntas_ao_entrevistador]
    linhas.append("CHECKLIST DO DIA DA ENTREVISTA:")
    linhas += [f"- {c}" for c in material.checklist]
    return "\n".join(linhas)


def _parecidos(a: str, b: str) -> bool:
    """Textos quase iguais: mesmo texto normalizado ou metade das palavras (com mais de 3 letras) em comum."""
    na, nb = normalizar(a), normalizar(b)
    if na == nb:
        return True
    pa = {p for p in re.findall(r"[a-z0-9]+", na) if len(p) > 3}
    pb = {p for p in re.findall(r"[a-z0-9]+", nb) if len(p) > 3}
    return bool(pa and pb) and len(pa & pb) / min(len(pa), len(pb)) >= 0.5


def _acrescentar(base: list[str], novos: list[str], limite: int) -> list[str]:
    resultado = list(base)
    for item in novos:
        if len(resultado) >= limite:
            break
        if item and not any(_parecidos(item, existente) for existente in resultado):
            resultado.append(item)
    return resultado


def completar_listas(
    vaga: Any,
    cv: Any,
    topicos: list[str],
    perguntas_ao_entrevistador: list[str],
    checklist: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """Junta as listas escritas pelo modelo com o material calculado em código, sem repetições.

    - topicos_revisao: os do código (lacunas primeiro) e, depois, os do modelo sobre outras habilidades; no máximo 8.
    - perguntas_ao_entrevistador: primeiro as do modelo (até 4), depois as do código até 6.
    - checklist: primeiro o do código, depois os do modelo que não repetem; no máximo 12.
    """
    banco = carregar_banco()
    material = montar_material(vaga, cv, banco)
    do_modelo = [t for t in topicos if t and t.strip()]
    termos_codigo = [termo for t in material.topicos for termo in termos_habilidade(t.habilidade, banco)]
    extras = [x for x in do_modelo if not any(_tem_termo(normalizar(x), termo) for termo in termos_codigo)]
    topicos_final = _acrescentar([t.titulo for t in material.topicos], extras, 8)
    perguntas_final = _acrescentar([], [p for p in perguntas_ao_entrevistador if p and p.strip()][:4], 6)
    perguntas_final = _acrescentar(perguntas_final, material.perguntas_ao_entrevistador, 6)
    checklist_final = _acrescentar(material.checklist, [c for c in checklist if c and c.strip()], 12)
    return topicos_final, perguntas_final, checklist_final
