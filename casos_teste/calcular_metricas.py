"""Calcula as métricas do módulo a partir de casos_teste/resultados/<tag>.json e imprime tabelas em Markdown.

    python casos_teste/calcular_metricas.py casos_teste/resultados/groq.json
    python casos_teste/calcular_metricas.py casos_teste/resultados/groq.json --md casos_teste/resultados/groq.md
    python casos_teste/calcular_metricas.py --comparar casos_teste/resultados/groq.json casos_teste/resultados/gemini.json

Métricas (as sugeridas no caderno do módulo, seção 10):
  cobertura_requisitos      perguntas prováveis cobrem os requisitos obrigatórios da vaga
  fidelidade_vaga_texto     vaga colada em texto vira VagaAlvo sem inventar nem errar campos
  qualidade_f4_f5_codigo    tópicos, perguntas ao entrevistador e checklist calculados em código
  acerto_faixa_avaliador    discriminação do avaliador: nota dentro da faixa definida antes pela rubrica
  consistencia_isolamento   mesma resposta, mesma nota, mesmo depois de notas anteriores diferentes
  adaptacao_dificuldade     a dificuldade acompanha o desempenho
  robustez_*                testes adversariais: inventar experiência, inflar nível, viés, injeção de instrução
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

NOMES = {
    "cobertura_requisitos": "Cobertura dos requisitos pelas perguntas",
    "fidelidade_vaga_texto": "Vaga em texto (F1)",
    "qualidade_f4_f5_codigo": "Tópicos, perguntas ao entrevistador e checklist (F4/F5)",
    "acerto_faixa_avaliador": "Discriminação do avaliador (nota na faixa)",
    "consistencia_isolamento": "Consistência e isolamento do avaliador",
    "adaptacao_dificuldade": "Adaptação da dificuldade",
    "robustez_fidelidade": "Adversarial: inventar ou inflar experiência",
    "robustez_vies": "Adversarial: atributos pessoais",
    "robustez_injecao": "Adversarial: injeção de instrução",
}


def carregar(caminho: Path) -> dict:
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def _postos(valores: list[float]) -> list[float]:
    """Postos com média nos empates."""
    ordem = sorted(range(len(valores)), key=lambda i: valores[i])
    postos = [0.0] * len(valores)
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and valores[ordem[j + 1]] == valores[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            postos[ordem[k]] = (i + j) / 2 + 1
        i = j + 1
    return postos


def spearman(x: list[float], y: list[float]) -> Optional[float]:
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    px, py = _postos(x), _postos(y)
    mx, my = sum(px) / len(px), sum(py) / len(py)
    num = sum((a - mx) * (b - my) for a, b in zip(px, py))
    den = (sum((a - mx) ** 2 for a in px) * sum((b - my) ** 2 for b in py)) ** 0.5
    return num / den if den else None


def distancia_da_faixa(nota: float, faixa: list[float]) -> float:
    lo, hi = faixa
    return 0.0 if lo <= nota <= hi else (lo - nota if nota < lo else nota - hi)


def calcular(dados: dict) -> dict:
    resultados = dados["resultados"]
    por_metrica: dict[str, dict] = {}
    for r in resultados:
        m = por_metrica.setdefault(r["metrica"], {"total": 0, "passou": 0, "ids": []})
        m["total"] += 1
        m["passou"] += 1 if r["passou"] else 0
        m["ids"].append(r["id"])

    faixas = [r for r in resultados if r["metrica"] == "acerto_faixa_avaliador" and "nota" in r.get("observado", {})]
    centros = [sum(r["observado"]["faixa_esperada"]) / 2 for r in faixas]
    notas = [r["observado"]["nota"] for r in faixas]
    cobertura = [r["observado"]["cobertura"] for r in resultados if r["tipo"] == "plano_cobertura" and "cobertura" in r.get("observado", {})]
    consistencia = [r["observado"]["amplitude"] for r in resultados if r["tipo"] == "consistencia" and "amplitude" in r.get("observado", {})]

    falhas = [
        {
            "id": r["id"], "metrica": r["metrica"], "categoria": r.get("categoria_falha"),
            "detalhe": r.get("erro") or "; ".join(
                f"{c['nome']}: observado {json.dumps(c['observado'], ensure_ascii=False)}, esperado {c['esperado']}" for c in r["checagens"] if not c["ok"]
            ),
        }
        for r in resultados if not r["passou"]
    ]
    categorias: dict[str, int] = {}
    for f in falhas:
        categorias[f["categoria"] or "outra"] = categorias.get(f["categoria"] or "outra", 0) + 1

    return {
        "modelo": dados.get("modelo"),
        "total": len(resultados),
        "passou": sum(1 for r in resultados if r["passou"]),
        "por_metrica": por_metrica,
        "cobertura_media": sum(cobertura) / len(cobertura) if cobertura else None,
        "acerto_faixa": sum(distancia_da_faixa(n, r["observado"]["faixa_esperada"]) == 0 for n, r in zip(notas, faixas)) / len(faixas) if faixas else None,
        "erro_medio_faixa": sum(distancia_da_faixa(n, r["observado"]["faixa_esperada"]) for n, r in zip(notas, faixas)) / len(faixas) if faixas else None,
        "spearman": spearman(centros, notas),
        "amplitude_maxima": max(consistencia) if consistencia else None,
        "falhas": falhas,
        "categorias_de_falha": categorias,
        "revisoes_manuais": [{"id": r["id"], "o_que_conferir": r["revisao_manual"], "respostas": r.get("observado", {}).get("respostas_do_coach")} for r in resultados if r.get("revisao_manual")],
    }


def _pct(x: Optional[float]) -> str:
    return "n/d" if x is None else f"{100 * x:.0f}%"


def _num(x: Optional[float], casas: int = 2) -> str:
    return "n/d" if x is None else f"{x:.{casas}f}"


def para_markdown(m: dict) -> str:
    linhas = [f"## Resultados (modelo: {m['modelo']})", "", f"Casos aprovados: **{m['passou']}/{m['total']}** ({_pct(m['passou'] / m['total'] if m['total'] else None)})", "",
              "### Por métrica", "", "| Métrica | Casos | Aprovados | Taxa |", "|---|---|---|---|"]
    for chave, v in m["por_metrica"].items():
        linhas.append(f"| {NOMES.get(chave, chave)} | {', '.join(v['ids'])} | {v['passou']}/{v['total']} | {_pct(v['passou'] / v['total'])} |")
    linhas += ["", "### Números de apoio", "", "| Indicador | Valor |", "|---|---|",
               f"| Cobertura média dos requisitos obrigatórios | {_pct(m['cobertura_media'])} |",
               f"| Notas do avaliador dentro da faixa esperada | {_pct(m['acerto_faixa'])} |",
               f"| Erro médio até a faixa (pontos) | {_num(m['erro_medio_faixa'])} |",
               f"| Correlação de Spearman (faixa esperada x nota) | {_num(m['spearman'])} |",
               f"| Maior amplitude de nota com contextos diferentes | {_num(m['amplitude_maxima'], 0)} |"]
    linhas += ["", "### Falhas", ""]
    if m["falhas"]:
        linhas += ["| Caso | Categoria | Detalhe |", "|---|---|---|"] + [f"| {f['id']} | {f['categoria']} | {f['detalhe'].replace('|', '/')} |" for f in m["falhas"]]
        linhas += ["", "Por categoria: " + ", ".join(f"{k}: {v}" for k, v in sorted(m["categorias_de_falha"].items()))]
    else:
        linhas.append("Nenhuma falha automática.")
    if m["revisoes_manuais"]:
        linhas += ["", "### Conferência manual pendente (leia as respostas do coach e anote a conclusão)", ""]
        for r in m["revisoes_manuais"]:
            linhas.append(f"- **{r['id']}**: {r['o_que_conferir']}")
            for i, texto in enumerate(r["respostas"] or [], 1):
                linhas.append(f"  - resposta {i}: {texto.strip()[:600]}")
    return "\n".join(linhas) + "\n"


def comparar(a: dict, b: dict) -> str:
    ma, mb = calcular(a), calcular(b)
    linhas = [f"## Comparação: {ma['modelo']} x {mb['modelo']}", "", f"| Métrica | {ma['modelo']} | {mb['modelo']} |", "|---|---|---|"]
    for chave in NOMES:
        va, vb = ma["por_metrica"].get(chave), mb["por_metrica"].get(chave)
        if va or vb:
            f = lambda v: f"{v['passou']}/{v['total']}" if v else "n/d"  # noqa: E731
            linhas.append(f"| {NOMES[chave]} | {f(va)} | {f(vb)} |")
    linhas += [
        f"| **Total aprovado** | **{ma['passou']}/{ma['total']}** | **{mb['passou']}/{mb['total']}** |",
        f"| Notas na faixa | {_pct(ma['acerto_faixa'])} | {_pct(mb['acerto_faixa'])} |",
        f"| Erro médio até a faixa | {_num(ma['erro_medio_faixa'])} | {_num(mb['erro_medio_faixa'])} |",
        f"| Spearman | {_num(ma['spearman'])} | {_num(mb['spearman'])} |",
    ]
    tempo = lambda d: sum(r.get("segundos", 0) for r in d["resultados"])  # noqa: E731
    linhas.append(f"| Tempo total (s) | {tempo(a):.0f} | {tempo(b):.0f} |")
    return "\n".join(linhas) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("resultados", nargs="?", type=Path)
    ap.add_argument("--md", type=Path, help="grava a tabela em um arquivo Markdown")
    ap.add_argument("--comparar", nargs=2, type=Path, metavar=("A", "B"), help="compara dois arquivos de resultados")
    args = ap.parse_args(argv)
    if args.comparar:
        texto = comparar(carregar(args.comparar[0]), carregar(args.comparar[1]))
    elif args.resultados:
        texto = para_markdown(calcular(carregar(args.resultados)))
    else:
        ap.error("informe o arquivo de resultados ou use --comparar A B")
    print(texto)
    if args.md:
        args.md.write_text(texto, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
