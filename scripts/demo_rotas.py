"""Demonstração das rotas do contrato em um comando só (substitui o /docs do navegador).

Com o servidor ligado (`python -m preparador_entrevistas.cli servir`), em outro terminal:

    python scripts/demo_rotas.py

Faz, com um único id de sessão: iniciar o preparo, iniciar a simulação, responder uma pergunta e buscar o
resultado (plano e relatório juntos). Usa só a biblioteca padrão do Python.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

CORPO_PADRAO = Path(__file__).resolve().parents[1] / "casos_teste" / "f01" / "corpo_iniciar.json"
RESPOSTA_PADRAO = (
    "Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL usando JOIN e agregações. "
    "Não tenho experiência com esse tema em produção, mas estudei na disciplina."
)


def chamar(metodo: str, url: str, corpo: dict | None = None) -> dict:
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    pedido = urllib.request.Request(url, data=dados, method=metodo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=180) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except urllib.error.HTTPError as erro:
        print(f"\nERRO {erro.code} em {metodo} {url}\n{erro.read().decode('utf-8', 'replace')}")
        sys.exit(1)
    except urllib.error.URLError as erro:
        print(f"\nNão consegui falar com o servidor ({erro.reason}).")
        print("Ele está ligado? Em outro terminal: python -m preparador_entrevistas.cli servir")
        sys.exit(1)


def passo(numero: int, titulo: str) -> None:
    print(f"\n=== {numero}. {titulo} ===")


def main() -> int:
    analisador = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("--url", default="http://localhost:7777", help="endereço do servidor (padrão: %(default)s)")
    analisador.add_argument("--corpo", type=Path, default=CORPO_PADRAO, help="JSON com vaga_alvo e curriculo")
    analisador.add_argument("--resposta", default=RESPOSTA_PADRAO, help="resposta dada à pergunta da simulação")
    args = analisador.parse_args()
    base = args.url.rstrip("/")

    corpo = json.loads(args.corpo.read_text(encoding="utf-8"))

    passo(1, "POST /contrato/iniciar")
    sessao = chamar("POST", f"{base}/contrato/iniciar", corpo)
    id_sessao = sessao["id_sessao"]
    print(f"id_sessao: {id_sessao}")
    print(sessao["mensagem"])

    passo(2, "POST /contrato/simulacao/{id_sessao}/iniciar")
    pergunta = chamar("POST", f"{base}/contrato/simulacao/{id_sessao}/iniciar", {"numero_perguntas": 1})
    print(f"Entrevistador: {pergunta['mensagem']}")

    passo(3, "POST /contrato/simulacao/{id_sessao}/responder")
    print(f"Você: {args.resposta}")
    avaliacao = chamar("POST", f"{base}/contrato/simulacao/{id_sessao}/responder", {"resposta": args.resposta})
    print(avaliacao["avaliacao"])
    print(f"Simulação concluída: {avaliacao['concluida']}")

    passo(4, "GET /contrato/resultado/{id_sessao}")
    saidas = chamar("GET", f"{base}/contrato/resultado/{id_sessao}")
    plano = saidas["plano_preparacao_entrevista"]
    relatorio = saidas["relatorio_entrevista"]
    print(f"Plano: {len(plano.get('perguntas', []))} perguntas")
    print(f"Relatório: nota geral {relatorio['nota_geral']}, {len(relatorio['perguntas'])} pergunta(s) avaliada(s)")
    for titulo, chave in (("Pontos fortes", "pontos_fortes"), ("Recomendações", "recomendacoes")):
        print(f"{titulo}:")
        for item in relatorio.get(chave, []):
            print(f"- {item}")
    print("\nTudo certo: as quatro rotas responderam com o mesmo id de sessão.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
