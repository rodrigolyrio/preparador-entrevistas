"""Linha de comando do módulo: conversar, simular e servir."""

import argparse
import sys
from pathlib import Path
from typing import Optional

from agno.db.sqlite import SqliteDb
from pydantic import ValidationError

from carreira_contratos import Curriculo, VagaAlvo, identificar, ler_json, salvar

from .config import ErroConfiguracao, carregar_configuracao
from .servico import ErroFidelidade, ErroModelo, Servico


def ler_entradas(arquivos: list[Path]) -> tuple[Optional[VagaAlvo], Optional[Curriculo]]:
    """Identifica cada arquivo pelo contrato e devolve a vaga-alvo (ou None) e o currículo (opcional)."""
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
    return vaga, cv


def vaga_final(servico, args, vaga: Optional[VagaAlvo], cv: Optional[Curriculo]) -> VagaAlvo:
    """Usa a VagaAlvo do arquivo ou monta uma a partir do texto colado (--vaga-texto)."""
    vaga_texto = getattr(args, "vaga_texto", None)
    if vaga_texto:
        if vaga is not None:
            raise ValueError("use um arquivo VagaAlvo em --entrada ou --vaga-texto, não os dois")
        id_formando = getattr(args, "id_formando", None) or (cv.cabecalho.id_formando if cv else None)
        if not id_formando:
            raise ValueError("com --vaga-texto, informe --id-formando ou um arquivo Curriculo em --entrada")
        return servico.vaga_do_texto(vaga_texto.read_text(encoding="utf-8"), id_formando)
    if vaga is None:
        raise ValueError("informe um arquivo VagaAlvo em --entrada ou o texto da vaga em --vaga-texto")
    return vaga


def criar_servico() -> tuple[Servico, object]:
    cfg = carregar_configuracao()
    db = SqliteDb(db_file=str(cfg.banco_sqlite))
    return Servico(cfg.modelo_llm, db, telemetria=cfg.telemetria), cfg


def cmd_conversar(args, entrada=input) -> int:
    vaga, cv = ler_entradas(args.entrada)
    servico, _ = criar_servico()
    vaga = vaga_final(servico, args, vaga, cv)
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


def cmd_simular(args, entrada=input) -> int:
    vaga, cv = ler_entradas(args.entrada)
    servico, _ = criar_servico()
    vaga = vaga_final(servico, args, vaga, cv)
    id_sessao, pergunta = servico.iniciar_simulacao(vaga, cv, args.perguntas)
    print(f"Sessão {id_sessao}. Digite /fim para encerrar a simulação.\n")
    print(f"\nEntrevistador: {pergunta}")

    while True:
        texto = entrada("\nVocê: ").strip()
        if texto == "/fim":
            break
        if not texto:
            print("Erro: a resposta não pode estar vazia.", file=sys.stderr)
            return 2
        avaliacao, proxima, concluida = servico.responder_simulacao(id_sessao, texto)
        print("\n" + avaliacao)
        if concluida:
            print("\nSimulação concluída.")
            break
        print(f"\nEntrevistador: {proxima}")

    if servico.historico_simulacao(id_sessao):
        doc = servico.relatorio_simulacao(id_sessao)
        salvar(doc, args.saida)
        print(f"\nRelatório da entrevista gravado em {args.saida} ({len(doc.perguntas)} perguntas).")
    else:
        print("\nNenhuma resposta foi registrada; nenhum relatório foi gravado.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="preparador-entrevistas", description="Módulo 5 do ecossistema: preparador de entrevistas.")
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("conversar", help="prepara a entrevista conversando no terminal")
    p_sim = sub.add_parser("simular", help="executa uma simulação curta e gera o relatório")
    for sp in (p, p_sim):
        sp.add_argument("--entrada", nargs="+", type=Path, default=[], help="arquivos VagaAlvo e, opcionalmente, Curriculo")
        sp.add_argument("--vaga-texto", type=Path, default=None, help="arquivo .txt com o texto da vaga (alternativa ao VagaAlvo em JSON)")
        sp.add_argument("--id-formando", default=None, help="identificador do formando (com --vaga-texto e sem currículo)")
    p.add_argument("--saida", type=Path, required=True, help="arquivo JSON do plano de preparação")
    p_sim.add_argument("--saida", type=Path, required=True, help="arquivo JSON do relatório da entrevista")
    p_sim.add_argument("--perguntas", type=int, default=5, help="número de perguntas da simulação (1 a 20)")
    p_srv = sub.add_parser("servir", help="inicia o servidor AgentOS com as rotas do contrato")
    p_srv.add_argument("--porta", type=int, default=None)
    args = parser.parse_args(argv)
    try:
        if args.comando == "servir":
            from .api import criar_agent_os

            servico, cfg = criar_servico()
            agent_os = criar_agent_os(servico, telemetria=cfg.telemetria)
            agent_os.serve(app=agent_os.get_app(), port=args.porta or cfg.porta)
            return 0
        return {"conversar": cmd_conversar, "simular": cmd_simular}[args.comando](args)
    except (ErroConfiguracao, ValueError, ValidationError, OSError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 2
    except ErroModelo as e:
        print(f"Erro: o provedor de IA não respondeu ({e}). Espere um minuto e tente de novo.", file=sys.stderr)
        return 4
    except ErroFidelidade as e:
        print("Erro: o resultado gerado contém informações que não constam nas fontes (conversa, currículo ou texto da vaga):\n- " + "\n- ".join(e.problemas), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
