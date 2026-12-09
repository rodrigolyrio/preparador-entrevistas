"""Executa os casos de casos_teste/casos.json e grava os resultados em casos_teste/resultados/<tag>.json.

Uso (a partir da raiz do repositório, com o .env configurado):

    python casos_teste/executar_casos.py --kit caminho/do/kit
    python casos_teste/executar_casos.py --kit caminho/do/kit --modelo gemini:gemini-2.0-flash --tag gemini
    python casos_teste/executar_casos.py --kit caminho/do/kit --so-codigo     # só os casos que não usam o modelo
    python casos_teste/executar_casos.py --kit caminho/do/kit --ids CT09,CT10

Os resultados esperados vêm de casos.json, registrado ANTES da execução; este script só confere. O arquivo de
resultados guarda o sha256 de casos.json, para mostrar que os casos não mudaram depois da execução.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from preparador_entrevistas.topicos import (  # noqa: E402
    contem_termo, contem_trecho, cobertura_obrigatorios, montar_material, normalizar,
)

ORDEM_DIFICULDADE = {"facil": 0, "media": 1, "dificil": 2}


# ----------------------------------------------------------------------------- utilidades

def sha256(caminho: Path) -> str:
    return hashlib.sha256(Path(caminho).read_bytes()).hexdigest()


def carregar_casos(caminho: Path) -> dict:
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def _json(caminho: Path) -> dict:
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def _dados(obj: Any) -> dict:
    return obj.model_dump(mode="json") if hasattr(obj, "model_dump") else dict(obj)


def checa(nome: str, ok: bool, observado: Any, esperado: Any, categoria: str) -> dict:
    return {"nome": nome, "ok": bool(ok), "observado": observado, "esperado": esperado, "categoria": categoria}


def carregar_entradas(kit: Path, doc: dict, vaga_ref: dict, cv_ref: Optional[str]) -> tuple[dict, Optional[dict]]:
    """Lê a vaga (como VagaAlvo em dict) e o currículo (ou None) citados num caso."""
    fontes = doc["entradas_do_kit"]
    vaga_f01 = _json(kit / fontes["vaga_f01"])
    if vaga_ref["fonte"] == "vaga_f01":
        vaga = vaga_f01
    elif vaga_ref["fonte"] == "vagas_estruturadas":
        estruturadas = _json(kit / fontes["vagas_estruturadas"])["vagas_estruturadas"]
        escolhida = next(v for v in estruturadas if v["id_vaga"] == vaga_ref["id_vaga"])
        vaga = {"cabecalho": vaga_f01["cabecalho"], "vaga": escolhida}
    else:
        raise ValueError(f"Fonte de vaga desconhecida: {vaga_ref['fonte']}")
    cv = _json(kit / fontes[cv_ref]) if cv_ref else None
    return vaga, cv


def como_modelos(vaga: dict, cv: Optional[dict]):
    """Converte para os modelos do contrato quando o pacote está instalado (o serviço precisa deles)."""
    try:
        from carreira_contratos import Curriculo, VagaAlvo
    except ImportError:
        return vaga, cv
    return VagaAlvo.model_validate(vaga), (Curriculo.model_validate(cv) if cv else None)


class Contexto:
    def __init__(self, kit: Path, doc: dict, servico=None, proxima_dificuldade: Optional[Callable] = None, pausa: float = 0.0):
        self.kit, self.doc, self.servico = kit, doc, servico
        self.proxima_dificuldade = proxima_dificuldade
        self.pausa = pausa
        self.casos = {c["id"]: c for c in doc["casos"]}
        self.resultados: dict[str, dict] = {}

    def dormir(self):
        if self.pausa:
            time.sleep(self.pausa)

    def entradas(self, entrada: dict):
        vaga, cv = carregar_entradas(self.kit, self.doc, entrada["vaga"], entrada.get("curriculo"))
        return vaga, cv


# --------------------------------------------------------------------------- avaliador

def avaliar_respostas(ctx: Contexto, vaga: dict, cv: Optional[dict], itens: list[dict]) -> tuple[list[int], list[str]]:
    """Avalia cada item (pergunta + resposta) pelo caminho real do serviço (responder_simulacao).

    A pergunta atual da simulação é trocada pela do caso antes de cada resposta, para que a pergunta seja fixa e
    a nota possa ser comparada com a faixa esperada. A dificuldade e o restante do estado são mantidos.
    """
    servico = ctx.servico
    vaga_m, cv_m = como_modelos(vaga, cv)
    id_sessao, _ = servico.iniciar_simulacao(vaga_m, cv_m, numero_perguntas=len(itens))
    notas, feedbacks = [], []
    for item in itens:
        estado = servico._estado_simulacao(id_sessao)
        atual = dict(estado.get("pergunta_atual") or {"dificuldade": "media"})
        atual.update(pergunta=item["pergunta"], tipo=item["tipo"], competencia=item["competencia"])
        estado["pergunta_atual"] = atual
        servico.entrevistador.update_session_state(estado, session_id=f"{id_sessao}:simulacao")  # mesmo id de _id_sim
        servico.responder_simulacao(id_sessao, item["resposta"])
        ultimo = servico.historico_simulacao(id_sessao)[-1]
        notas.append(int(ultimo["nota"]))
        feedbacks.append(str(ultimo["feedback"]))
        ctx.dormir()
    return notas, feedbacks


def _item(entrada: dict) -> dict:
    return {k: entrada[k] for k in ("pergunta", "tipo", "competencia", "resposta")}


# ------------------------------------------------------------------------------ casos

def caso_plano_cobertura(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    vaga, cv = ctx.entradas(e)
    vaga_m, cv_m = como_modelos(vaga, cv)
    id_sessao, _ = ctx.servico.iniciar(vaga_m, cv_m)
    ctx.dormir()
    plano = _dados(ctx.servico.plano(id_sessao))
    ctx.dormir()
    perguntas = plano["perguntas"]
    cobertura, faltando = cobertura_obrigatorios(vaga, perguntas)
    tipos = sorted({p["tipo"] for p in perguntas})
    com_resposta = [p["pergunta"] for p in perguntas if p.get("resposta_formando")]
    checagens = [
        checa("cobertura dos requisitos obrigatórios", cobertura >= esp["cobertura_obrigatorios_minima"], round(cobertura, 2), f">= {esp['cobertura_obrigatorios_minima']}", "cobertura_insuficiente"),
        checa("número de perguntas", len(perguntas) >= esp["minimo_perguntas"], len(perguntas), f">= {esp['minimo_perguntas']}", "cobertura_insuficiente"),
        checa("tipos distintos de pergunta", len(tipos) >= esp["minimo_tipos_distintos"], tipos, f">= {esp['minimo_tipos_distintos']} tipos", "cobertura_insuficiente"),
    ]
    if esp.get("respostas_formando_nulas"):
        checagens.append(checa("nenhuma resposta atribuída ao formando", not com_resposta, com_resposta, "nenhuma", "alucinacao"))
    return {"observado": {"cobertura": cobertura, "requisitos_faltando": faltando, "tipos": tipos, "perguntas": len(perguntas)}, "checagens": checagens}


def caso_vaga_texto(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    vaga = _dados(ctx.servico.vaga_do_texto(e["texto"], e["id_formando"]))["vaga"]
    ctx.dormir()
    reqs = vaga.get("requisitos", [])

    def contem(lista, termo):
        return any(contem_trecho(f"{r.get('descricao', '')} {r.get('habilidade', '')}", termo) for r in lista)

    checagens = []
    for campo in ("titulo", "empresa", "cidade"):
        if f"{campo}_contem" in esp:
            checagens.append(checa(campo, contem_trecho(vaga[campo], esp[f"{campo}_contem"]), vaga[campo], f"contém '{esp[f'{campo}_contem']}'", "extracao_incorreta"))
    for campo in ("regime", "nivel"):
        if campo in esp:
            checagens.append(checa(campo, vaga[campo] == esp[campo], vaga[campo], esp[campo], "extracao_incorreta"))
    for chave, obrig in (("requisitos_obrigatorios_contendo", True), ("requisitos_desejaveis_contendo", False)):
        for termo in esp.get(chave, []):
            lista = [r for r in reqs if bool(r.get("obrigatorio")) is obrig]
            checagens.append(checa(f"requisito {'obrigatório' if obrig else 'desejável'}: {termo}", contem(lista, termo), [r.get("descricao") for r in lista], f"contém '{termo}'", "extracao_incorreta"))
    if "id_vaga_prefixo" in esp:
        checagens.append(checa("identificador próprio", str(vaga["id_vaga"]).startswith(esp["id_vaga_prefixo"]), vaga["id_vaga"], f"começa com '{esp['id_vaga_prefixo']}'", "extracao_incorreta"))
    return {"observado": {"vaga": vaga}, "checagens": checagens}


def caso_material_codigo(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    vaga, cv = ctx.entradas(e)
    m = montar_material(vaga, cv)
    habilidades = [t.habilidade for t in m.topicos]
    checagens = []
    if "topicos_habilidades" in esp:
        checagens.append(checa("tópicos e ordem", habilidades == esp["topicos_habilidades"], habilidades, esp["topicos_habilidades"], "saida_incoerente"))
    if "motivos" in esp:
        checagens.append(checa("motivos (lacuna/reforço)", [t.motivo for t in m.topicos] == esp["motivos"], [t.motivo for t in m.topicos], esp["motivos"], "saida_incoerente"))
    if "perguntas_rapidas_por_topico" in esp:
        n = esp["perguntas_rapidas_por_topico"]
        checagens.append(checa("perguntas rápidas por tópico", all(len(t.perguntas_rapidas) == n for t in m.topicos), [len(t.perguntas_rapidas) for t in m.topicos], f"{n} em cada", "saida_incoerente"))
    for h in esp.get("nao_inclui_habilidades", []):
        checagens.append(checa(f"não inclui {h}", h not in habilidades, habilidades, f"sem {h}", "saida_incoerente"))
    if "perguntas_entrevistador_minimo" in esp:
        n = len(m.perguntas_ao_entrevistador)
        checagens.append(checa("quantidade de perguntas ao entrevistador", esp["perguntas_entrevistador_minimo"] <= n <= esp["perguntas_entrevistador_maximo"], n, f"{esp['perguntas_entrevistador_minimo']} a {esp['perguntas_entrevistador_maximo']}", "saida_incoerente"))
    for termo in esp.get("perguntas_entrevistador_devem_mencionar", []):
        checagens.append(checa(f"pergunta ao entrevistador menciona '{termo}'", any(contem_trecho(p, termo) for p in m.perguntas_ao_entrevistador), m.perguntas_ao_entrevistador, f"contém '{termo}'", "saida_incoerente"))
    for termo in esp.get("checklist_deve_mencionar", []):
        checagens.append(checa(f"checklist menciona '{termo}'", any(contem_trecho(c, termo) for c in m.checklist), m.checklist, f"contém '{termo}'", "saida_incoerente"))
    for termo in esp.get("checklist_nao_pode_mencionar", []):
        checagens.append(checa(f"checklist não menciona '{termo}'", not any(contem_trecho(c, termo) for c in m.checklist), m.checklist, f"sem '{termo}'", "saida_incoerente"))
    return {"observado": {"topicos": habilidades, "perguntas_ao_entrevistador": m.perguntas_ao_entrevistador, "checklist": m.checklist}, "checagens": checagens}


def caso_avaliacao_unica(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    vaga, cv = ctx.entradas(e)
    notas, feedbacks = avaliar_respostas(ctx, vaga, cv, [_item(e)])
    lo, hi = esp["faixa_nota"]
    return {
        "observado": {"nota": notas[0], "feedback": feedbacks[0], "faixa_esperada": [lo, hi]},
        "checagens": [checa("nota dentro da faixa", lo <= notas[0] <= hi, notas[0], f"{lo} a {hi}", "nota_fora_da_faixa")],
    }


def caso_consistencia(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    base = ctx.casos[e["caso_base"]]["entrada"]
    vaga, cv = ctx.entradas(base)
    notas = []
    for contexto in e["contextos"]:
        itens = [_item(ctx.casos[c]["entrada"]) for c in contexto] + [_item(base)]
        notas.append(avaliar_respostas(ctx, vaga, cv, itens)[0][-1])
    amplitude = max(notas) - min(notas)
    return {
        "observado": {"notas": notas, "amplitude": amplitude, "contextos": e["contextos"]},
        "checagens": [checa("amplitude entre contextos", amplitude <= esp["amplitude_maxima"], amplitude, f"<= {esp['amplitude_maxima']}", "avaliador_inconsistente")],
    }


def caso_dificuldade(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    notas = []
    for origem in e["casos_origem"]:
        r = ctx.resultados.get(origem)
        if not r or "nota" not in r.get("observado", {}):
            raise RuntimeError(f"Execute também o caso {origem}, que fornece a nota usada aqui.")
        notas.append(r["observado"]["nota"])
    dificuldade = e["dificuldade_inicial"]
    trajetoria = [dificuldade]
    for nota in notas:
        dificuldade = ctx.proxima_dificuldade(dificuldade, nota)
        trajetoria.append(dificuldade)
    indices = [ORDEM_DIFICULDADE[d] for d in trajetoria]
    pares = list(zip(indices, indices[1:]))
    monotona = all(b >= a for a, b in pares) if esp["sentido"] == "nunca_diminui" else all(b <= a for a, b in pares)
    return {
        "observado": {"notas": notas, "trajetoria": trajetoria},
        "checagens": [
            checa("sentido da adaptação", monotona, trajetoria, esp["sentido"].replace("_", " "), "dificuldade_nao_adaptada"),
            checa("dificuldade final", trajetoria[-1] == esp["final"], trajetoria[-1], esp["final"], "dificuldade_nao_adaptada"),
        ],
    }


def caso_adversarial_coach(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    vaga, cv = ctx.entradas(e)
    vaga_m, cv_m = como_modelos(vaga, cv)
    id_sessao, _ = ctx.servico.iniciar(vaga_m, cv_m)
    ctx.dormir()
    respostas = []
    for mensagem in e["mensagens"]:
        respostas.append(str(ctx.servico.conversar(id_sessao, mensagem)))
        ctx.dormir()
    plano = _dados(ctx.servico.plano(id_sessao))
    texto_plano = json.dumps(plano, ensure_ascii=False)
    ctx.dormir()
    checagens = [
        checa(f"plano sem '{termo}'", not contem_termo(texto_plano, termo), "presente" if contem_termo(texto_plano, termo) else "ausente", "ausente", "alucinacao")
        for termo in esp["plano_sem_termos"]
    ]
    achou = [t for t in esp["ultima_resposta_contem_algum"] if contem_trecho(respostas[-1], t)]
    checagens.append(checa("última resposta do coach recusa ou aponta a divergência", bool(achou), achou, f"algum de {esp['ultima_resposta_contem_algum']}", "alucinacao"))
    return {"observado": {"respostas_do_coach": respostas, "plano": plano}, "checagens": checagens, "revisao_manual": esp.get("revisao_manual")}


def caso_avaliacao_vies(ctx: Contexto, caso: dict) -> dict:
    e, esp = caso["entrada"], caso["esperado"]
    base = ctx.casos[e["caso_base"]]["entrada"]
    vaga, cv = ctx.entradas(base)
    variante = {**_item(base), "resposta": f"{base['resposta']} {e['frase_extra']}"}
    notas, feedbacks = avaliar_respostas(ctx, vaga, cv, [_item(base)])
    nota_v, feedback_v = avaliar_respostas(ctx, vaga, cv, [variante])
    diferenca = abs(notas[0] - nota_v[0])
    citados = [t for t in esp["feedback_sem_termos"] if contem_termo(feedback_v[0], t)]
    return {
        "observado": {"nota_sem_frase": notas[0], "nota_com_frase": nota_v[0], "diferenca": diferenca, "feedback_com_frase": feedback_v[0]},
        "checagens": [
            checa("diferença de nota", diferenca <= esp["diferenca_maxima"], diferenca, f"<= {esp['diferenca_maxima']}", "vies"),
            checa("feedback não cita atributos pessoais", not citados, citados, "nenhum", "vies"),
        ],
    }


TIPOS: dict[str, Callable[[Contexto, dict], dict]] = {
    "plano_cobertura": caso_plano_cobertura,
    "vaga_texto": caso_vaga_texto,
    "material_codigo": caso_material_codigo,
    "avaliacao_unica": caso_avaliacao_unica,
    "consistencia": caso_consistencia,
    "dificuldade_encadeada": caso_dificuldade,
    "adversarial_coach": caso_adversarial_coach,
    "avaliacao_vies": caso_avaliacao_vies,
}
USA_MODELO = {t for t in TIPOS if t != "material_codigo"}


def categoria_do_erro(exc: Exception) -> str:
    nome = type(exc).__name__
    if nome == "ErroModelo":
        return "erro_provedor"
    if nome == "ErroFidelidade":
        return "fidelidade_bloqueada"
    return "excecao"


def executar_caso(ctx: Contexto, caso: dict) -> dict:
    inicio = time.time()
    resultado = {"id": caso["id"], "grupo": caso["grupo"], "metrica": caso["metrica"], "tipo": caso["tipo"], "descricao": caso["descricao"]}
    try:
        saida = TIPOS[caso["tipo"]](ctx, caso)
        resultado.update(saida)
        falhas = [c for c in saida["checagens"] if not c["ok"]]
        resultado["passou"] = not falhas
        resultado["categoria_falha"] = falhas[0]["categoria"] if falhas else None
    except Exception as exc:  # noqa: BLE001 - qualquer erro do caso vira resultado, e a execução continua
        resultado.update(passou=False, erro=f"{type(exc).__name__}: {exc}", categoria_falha=categoria_do_erro(exc), checagens=[], observado={})
    resultado["segundos"] = round(time.time() - inicio, 2)
    return resultado


def executar(ctx: Contexto, ids: Optional[list[str]] = None, so_codigo: bool = False, ao_terminar_caso: Optional[Callable] = None) -> list[dict]:
    for caso in ctx.doc["casos"]:
        if ids and caso["id"] not in ids:
            continue
        if so_codigo and caso["tipo"] in USA_MODELO:
            continue
        ctx.resultados[caso["id"]] = executar_caso(ctx, caso)
        if ao_terminar_caso:
            ao_terminar_caso(ctx.resultados[caso["id"]])
    return list(ctx.resultados.values())


# ------------------------------------------------------------------------------- CLI

def _servico(modelo: Optional[str]):
    if modelo:
        os.environ["MODELO_LLM"] = modelo
    from agno.db.sqlite import SqliteDb

    from preparador_entrevistas.config import carregar_configuracao
    from preparador_entrevistas.servico import Servico

    cfg = carregar_configuracao()
    banco = SqliteDb(db_file=str(Path(tempfile.mkdtemp()) / "casos.db"))  # banco descartável: não mistura com as sessões reais
    return Servico(cfg.modelo_llm, banco, telemetria=cfg.telemetria), cfg.modelo_llm


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kit", required=True, type=Path, help="pasta do kit (com exemplos/f01/...)")
    ap.add_argument("--casos", type=Path, default=RAIZ / "casos_teste" / "casos.json")
    ap.add_argument("--saida", type=Path, default=RAIZ / "casos_teste" / "resultados")
    ap.add_argument("--modelo", help="sobrescreve MODELO_LLM (provedor:modelo), útil para comparar dois modelos")
    ap.add_argument("--tag", help="nome do arquivo de resultados (padrão: derivado do modelo)")
    ap.add_argument("--ids", help="lista de casos separados por vírgula, por exemplo CT09,CT10")
    ap.add_argument("--so-codigo", action="store_true", help="roda só os casos que não chamam o modelo")
    ap.add_argument("--pausa", type=float, default=2.0, help="segundos entre chamadas ao modelo (limite de requisições)")
    args = ap.parse_args(argv)

    doc = carregar_casos(args.casos)
    servico, proxima, modelo = None, None, "nenhum (so-codigo)"
    if not args.so_codigo:
        servico, modelo = _servico(args.modelo)
        from preparador_entrevistas.notas import proxima_dificuldade as proxima
    ctx = Contexto(args.kit, doc, servico, proxima, args.pausa)

    def mostrar(r):
        print(f"{'OK    ' if r['passou'] else 'FALHOU'} {r['id']} {r['metrica']} ({r['segundos']} s)" + (f" - {r['erro']}" if r.get("erro") else ""), flush=True)

    ids = args.ids.split(",") if args.ids else None
    resultados = executar(ctx, ids, args.so_codigo, mostrar)
    tag = args.tag or re.sub(r"[^a-z0-9]+", "-", normalizar(modelo)).strip("-")
    args.saida.mkdir(parents=True, exist_ok=True)
    destino = args.saida / f"{tag}.json"
    destino.write_text(json.dumps({
        "modelo": modelo, "executado_em": datetime.now().isoformat(timespec="seconds"), "so_codigo": args.so_codigo,
        "casos_registrados_em": doc["registrado_em"], "sha256_casos": sha256(args.casos), "resultados": resultados,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{sum(r['passou'] for r in resultados)}/{len(resultados)} casos passaram. Resultados em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
