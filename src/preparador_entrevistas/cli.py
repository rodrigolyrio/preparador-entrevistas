"""Linha de comando do módulo: conversar (e, em seguida, servir)."""

import argparse
import sys
from pathlib import Path
from typing import Optional

from agno.db.sqlite import SqliteDb
from pydantic import ValidationError

from carreira_contratos import Curriculo, VagaAlvo, identificar, ler_json, salvar

from .config import ErroConfiguracao, carregar_configuracao
from .servico import ErroFidelidade, Servico


def ler_entradas(arquivos: list[Path]) -> tuple[VagaAlvo, Optional[Curriculo]]:
    """Identifica cada arquivo pelo contrato e devolve a vaga-alvo e o currículo (opcional)."""
    vaga, cv = None, None
    for arq in arquivos:
        dados = ler_json(arq)
        tipos = identificar(dados)
        if tipos == ["VagaAlvo"]:
            vaga = VagaAlvo.model_validate(dados)
        elif tipos == ["Curriculo"]:
            cv = Curriculo.model_validate(dados)
        else:
            raise ValueError(f"{arq}: esperado VagaAlvo ou Curriculo, identificado {tipos or 'nenhum modelo'}")
    if vaga is None:
        raise ValueError("informe um arquivo VagaAlvo em --entrada")
    return vaga, cv


def criar_servico() -> tuple[Servico, object]:
    cfg = carregar_configuracao()
    db = SqliteDb(db_file=str(cfg.banco_sqlite))
    return Servico(cfg.modelo_llm, db, telemetria=cfg.telemetria), cfg


def cmd_conversar(args, entrada=input) -> int:
    vaga, cv = ler_entradas(args.entrada)
    servico, _ = criar_servico()
    id_sessao, mensagem = servico.iniciar(vaga, cv)
    print(f"Sessão {id_sessao}. Digite /fim para gravar o plano de preparação e sair.\n")
    print(mensagem)
    while True:
        texto = entrada("\nVocê: ").strip()
        if texto == "/fim":
            break
        if texto:
            print("\n" + servico.conversar(id_sessao, texto))
    doc = servico.plano(id_sessao)
    salvar(doc, args.saida)
    print(f"\nPlano de preparação gravado em {args.saida} ({len(doc.perguntas)} perguntas).")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="preparador-entrevistas", description="Módulo 5 do ecossistema: preparador de entrevistas.")
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("conversar", help="prepara a entrevista conversando no terminal")
    p.add_argument("--entrada", nargs="+", type=Path, required=True, help="arquivos VagaAlvo e, opcionalmente, Curriculo")
    p.add_argument("--saida", type=Path, required=True, help="arquivo JSON do plano de preparação")
    args = parser.parse_args(argv)
    try:
        return {"conversar": cmd_conversar}[args.comando](args)
    except (ErroConfiguracao, ValueError, ValidationError, OSError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 2
    except ErroFidelidade as e:
        print("Erro: o plano gerado contém informações que o formando não forneceu:\n- " + "\n- ".join(e.problemas), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
