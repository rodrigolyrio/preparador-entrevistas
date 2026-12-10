import json

import pytest

from carreira_contratos import PlanoPreparacaoEntrevista, salvar
from preparador_entrevistas import cli
from preparador_entrevistas.fidelidade import verificar_plano
from preparador_entrevistas.metricas import cobertura_requisitos
from preparador_entrevistas.modelos import RascunhoPlano
from preparador_entrevistas.servico import ErroFidelidade, SessaoInexistente

from conftest import rascunho_plano


def test_fidelidade_aceita_resposta_do_formando(cv):
    fala = "Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL."
    ok = RascunhoPlano.model_validate_json(rascunho_plano())
    assert verificar_plano(ok, fala, cv) == []


def test_fidelidade_barra_experiencia_inventada(cv):
    inventado = RascunhoPlano.model_validate_json(rascunho_plano("Liderei uma equipe de dez pessoas migrando o data warehouse para Snowflake na Amazon."))
    problemas = verificar_plano(inventado, "Ajudei colegas na monitoria.", cv)
    assert problemas and "não relatou" in problemas[0]


def test_fidelidade_plano_vazio(cv):
    assert verificar_plano(RascunhoPlano(perguntas=[]), "", cv) == ["O plano não tem nenhuma pergunta."]


def test_conversa_e_plano(fabrica, cv, vaga):
    servico, modelo = fabrica("Perguntas prováveis: ...", "Boa! Conte sua experiência.", rascunho_plano())
    id_sessao, msg = servico.iniciar(vaga, cv)
    assert msg == "Perguntas prováveis: ..."
    assert servico.conversar(id_sessao, "Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL.") == "Boa! Conte sua experiência."
    plano = servico.plano(id_sessao)
    assert isinstance(plano, PlanoPreparacaoEntrevista)
    assert plano.id_vaga == "vt01" and plano.cabecalho.modulo == "preparador_entrevistas" and plano.cabecalho.id_formando == "t01"


def test_plano_corrige_invencao(fabrica, cv, vaga):
    inventado = rascunho_plano("Trabalhei cinco anos na Google como engenheira de machine learning sênior.")
    servico, modelo = fabrica("Olá", "Ok", inventado, rascunho_plano())
    id_sessao, _ = servico.iniciar(vaga, cv)
    servico.conversar(id_sessao, "Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL.")
    servico.plano(id_sessao)
    assert modelo.chamadas == 4


def test_plano_apaga_resposta_inventada_apos_tentativas(fabrica, cv, vaga):
    inventado = rascunho_plano("Trabalhei cinco anos na Google como engenheira de machine learning sênior.")
    servico, _ = fabrica("Olá", inventado, inventado, inventado)
    id_sessao, _ = servico.iniciar(vaga, cv)
    plano = servico.plano(id_sessao)
    # a pergunta continua no plano, mas sem a resposta inventada
    assert plano.perguntas and all(p.resposta_formando is None and p.feedback is None for p in plano.perguntas)


def test_sessao_inexistente(fabrica):
    servico, _ = fabrica()
    with pytest.raises(SessaoInexistente):
        servico.conversar("nao-existe", "oi")


def test_cobertura_requisitos(vaga):
    plano = PlanoPreparacaoEntrevista.model_validate({
        "cabecalho": vaga.cabecalho.model_dump(mode="json"), "id_vaga": "vt01", **json.loads(rascunho_plano())})
    # SQL aparece nas perguntas; Power BI não aparece (só "Medidas DAX")
    assert cobertura_requisitos(plano, vaga) == 0.5


def test_cli_conversar(fabrica, cv, vaga, tmp_path, monkeypatch):
    servico, _ = fabrica("Perguntas...", "Ajustada.", rascunho_plano())
    monkeypatch.setattr(cli, "criar_servico", lambda: (servico, None))
    salvar(vaga, tmp_path / "vaga.json")
    salvar(cv, tmp_path / "cv.json")
    falas = iter(["Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL.", "/fim"])
    args = cli.argparse.Namespace(entrada=[tmp_path / "vaga.json", tmp_path / "cv.json"], saida=tmp_path / "plano.json")
    assert cli.cmd_conversar(args, entrada=lambda _: next(falas)) == 0
    PlanoPreparacaoEntrevista.model_validate(json.loads((tmp_path / "plano.json").read_text(encoding="utf-8")))


def test_cli_sem_vaga(cv, tmp_path):
    salvar(cv, tmp_path / "cv.json")
    assert cli.main(["conversar", "--entrada", str(tmp_path / "cv.json"), "--saida", str(tmp_path / "p.json")]) == 2


def test_config_exige_modelo(monkeypatch, tmp_path, vaga, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MODELO_LLM", raising=False)
    monkeypatch.setattr("preparador_entrevistas.config.load_dotenv", lambda *a, **k: None)
    salvar(vaga, tmp_path / "vaga.json")
    assert cli.main(["conversar", "--entrada", "vaga.json", "--saida", "p.json"]) == 2
    assert "MODELO_LLM" in capsys.readouterr().err


def test_simulacao_curta_avaliada(fabrica, cv, vaga):
    avaliacao = json.dumps({"nota": 8, "feedback": "Mantenha a explicação clara e inclua um resultado."})
    servico, modelo = fabrica(
        "Como você usa SQL para analisar entregas?",
        avaliacao,
        "Explique uma situação em que você precisou identificar um problema.",
        avaliacao,
    )
    id_sessao, primeira = servico.iniciar_simulacao(vaga, cv, numero_perguntas=2)
    assert "SQL" in primeira

    resultado, segunda, concluida = servico.responder_simulacao(
        id_sessao,
        "Na monitoria, ajudei colegas a escrever consultas SQL.",
    )
    assert "Nota: 8/10" in resultado
    assert segunda and not concluida

    resultado, segunda, concluida = servico.responder_simulacao(
        id_sessao,
        "Ajudei colegas a identificar quais consultas estavam incorretas.",
    )
    assert "Nota: 8/10" in resultado
    assert segunda is None and concluida

    relatorio = servico.relatorio_simulacao(id_sessao)
    assert len(relatorio.perguntas) == 2
    assert relatorio.nota_geral == 8.0
    assert len(servico.historico_simulacao(id_sessao)) == 2


@pytest.mark.parametrize("numero_perguntas", [0, 21])
def test_simulacao_rejeita_numero_de_perguntas_fora_do_limite(fabrica, cv, vaga, numero_perguntas):
    servico, modelo = fabrica()
    with pytest.raises(ValueError, match="entre 1 e 20"):
        servico.iniciar_simulacao(vaga, cv, numero_perguntas)
    assert modelo.chamadas == 0


def _pergunta(**campos):
    base = {"pergunta": "Como você usa SQL?", "tipo": "tecnica", "competencia": "SQL"}
    return json.dumps({**base, **campos}, ensure_ascii=False)


def test_dificuldade_decidida_pelo_codigo(fabrica, cv, vaga):
    nota = json.dumps({"nota": 9, "feedback": "Mantenha a clareza."})
    servico, _ = fabrica(_pergunta(), nota, _pergunta(dificuldade="media"), nota)
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=3)
    servico.responder_simulacao(id_sessao, "Na monitoria ajudei colegas com SQL.")
    estado = servico.entrevistador.get_session_state(session_id=f"{id_sessao}:simulacao")
    assert estado["dificuldade"] == "dificil"
    assert estado["pergunta_atual"]["dificuldade"] == "dificil"


def test_texto_livre_do_modelo_e_normalizado(fabrica, cv, vaga):
    nota = json.dumps({"nota": 7, "feedback": "Mantenha X e melhore Y."})
    servico, _ = fabrica(_pergunta(tipo="Técnica", dificuldade="Média"), nota, _pergunta(competencia=" sql "), nota)
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=2)
    servico.responder_simulacao(id_sessao, "Resposta um sobre consultas.")
    servico.responder_simulacao(id_sessao, "Resposta dois sobre consultas.")
    relatorio = servico.relatorio_simulacao(id_sessao)
    assert [n.competencia for n in relatorio.notas_competencia] == ["SQL"]


def test_relatorio_sem_respostas_da_erro_claro(fabrica, cv, vaga):
    servico, _ = fabrica(_pergunta())
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=2)
    with pytest.raises(ValueError, match="Nenhuma pergunta"):
        servico.relatorio_simulacao(id_sessao)


@pytest.mark.parametrize("resposta", ["", "   "])
def test_resposta_vazia_rejeitada_sem_chamar_avaliador_ou_alterar_historico(fabrica, cv, vaga, resposta):
    servico, modelo = fabrica(_pergunta())
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=1)
    chamadas = modelo.chamadas

    with pytest.raises(ValueError, match="não pode estar vazia"):
        servico.responder_simulacao(id_sessao, resposta)

    assert modelo.chamadas == chamadas
    assert servico.historico_simulacao(id_sessao) == []


def test_resposta_extra_rejeitada_com_mensagem_de_simulacao_concluida(fabrica, cv, vaga):
    nota = json.dumps({"nota": 8, "feedback": "Mantenha a clareza."})
    servico, modelo = fabrica(_pergunta(), nota)
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=1)
    servico.responder_simulacao(id_sessao, "Uso GROUP BY na monitoria.")
    chamadas = modelo.chamadas
    historico = servico.historico_simulacao(id_sessao)

    with pytest.raises(ValueError, match="já foi concluída"):
        servico.responder_simulacao(id_sessao, "Esta resposta não deve ser avaliada.")

    assert modelo.chamadas == chamadas
    assert servico.historico_simulacao(id_sessao) == historico


def test_cli_rejeita_resposta_vazia_com_codigo_2(fabrica, cv, vaga, tmp_path, monkeypatch, capsys):
    servico, modelo = fabrica(_pergunta())
    sessoes = []
    iniciar = servico.iniciar_simulacao

    def iniciar_e_guardar_sessao(*args, **kwargs):
        id_sessao, pergunta = iniciar(*args, **kwargs)
        sessoes.append(id_sessao)
        return id_sessao, pergunta

    monkeypatch.setattr(cli, "ler_entradas", lambda _: (vaga, cv))
    monkeypatch.setattr(cli, "vaga_final", lambda _servico, _args, v, _cv: v)
    monkeypatch.setattr(cli, "criar_servico", lambda: (servico, None))
    monkeypatch.setattr(servico, "iniciar_simulacao", iniciar_e_guardar_sessao)
    args = cli.argparse.Namespace(
        entrada=[],
        vaga_texto=None,
        id_formando=None,
        saida=tmp_path / "relatorio.json",
        perguntas=1,
    )
    chamadas = 0

    def resposta_vazia(_):
        nonlocal chamadas
        chamadas += 1
        return "   "

    assert cli.cmd_simular(args, entrada=resposta_vazia) == 2
    assert "resposta não pode estar vazia" in capsys.readouterr().err
    assert modelo.chamadas == 1
    assert servico.historico_simulacao(sessoes[0]) == []


def test_prompt_do_entrevistador_nao_cresce_e_nao_repete_perguntas(fabrica, cv, vaga):
    nota = json.dumps({"nota": 6, "feedback": "Mantenha X e melhore Y."})
    servico, modelo = fabrica(
        _pergunta(pergunta="Pergunta um sobre SQL?"), nota,
        _pergunta(pergunta="Pergunta dois sobre Power BI?", competencia="Power BI"), nota,
        _pergunta(pergunta="Pergunta tres sobre estatística?", competencia="Estatística"),
    )
    tamanhos, prompts = [], []
    original = modelo.invoke

    def espiao(*args, **kwargs):
        mensagens = kwargs.get("messages") or args[0]
        texto = "\n".join(str(getattr(m, "content", "")) for m in mensagens)
        tamanhos.append(len(texto))
        prompts.append(texto)
        return original(*args, **kwargs)

    modelo.invoke = espiao
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=3)
    servico.responder_simulacao(id_sessao, "Resposta um sobre consultas.")
    servico.responder_simulacao(id_sessao, "Resposta dois sobre painéis.")
    entrevistador = [t for t, p in zip(tamanhos, prompts) if "Faça a próxima pergunta" in p or "Inicie uma simulação" in p]
    assert max(entrevistador) < 1.6 * min(entrevistador)          # não cresce a cada rodada
    ultimo = [p for p in prompts if "Faça a próxima pergunta" in p][-1]
    assert "Pergunta um sobre SQL?" in ultimo and "Pergunta dois sobre Power BI?" in ultimo
    assert "Mantenha X e melhore Y." not in ultimo                # feedback/nota não vão ao entrevistador


SINTESE = json.dumps({
    "pontos_fortes": ["Domínio de SQL"],
    "pontos_melhorar": ["Detalhar a modelagem no Power BI"],
    "recomendacoes": ["Revisar medidas DAX antes da entrevista"],
    "comentarios": [{"competencia": "SQL", "comentario": "Boa base em consultas."}],
}, ensure_ascii=False)


def _simulacao_de_uma_pergunta(fabrica, cv, vaga, *extras):
    nota = json.dumps({"nota": 8, "feedback": "Mantenha a clareza e inclua um resultado."})
    servico, modelo = fabrica(_pergunta(), nota, *extras)
    id_sessao, _ = servico.iniciar_simulacao(vaga, cv, numero_perguntas=1)
    servico.responder_simulacao(id_sessao, "Uso GROUP BY na monitoria de Banco de Dados.")
    return servico, modelo, id_sessao


def test_relatorio_traz_sintese_e_comentarios(fabrica, cv, vaga):
    servico, _, id_sessao = _simulacao_de_uma_pergunta(fabrica, cv, vaga, SINTESE)
    relatorio = servico.relatorio_simulacao(id_sessao)
    assert relatorio.pontos_fortes == ["Domínio de SQL"]
    assert relatorio.recomendacoes == ["Revisar medidas DAX antes da entrevista"]
    assert relatorio.notas_competencia[0].comentario == "Boa base em consultas."
    assert relatorio.nota_geral == 8.0          # as notas continuam vindo do código


def test_sintese_e_guardada_e_falha_nao_derruba_o_relatorio(fabrica, cv, vaga):
    servico, modelo, id_sessao = _simulacao_de_uma_pergunta(fabrica, cv, vaga, SINTESE)
    servico.relatorio_simulacao(id_sessao)
    chamadas = modelo.chamadas
    servico.relatorio_simulacao(id_sessao)
    assert modelo.chamadas == chamadas          # segunda consulta não chama a IA de novo

    servico2, _, id2 = _simulacao_de_uma_pergunta(fabrica, cv, vaga, "texto que não é JSON")
    relatorio = servico2.relatorio_simulacao(id2)
    assert relatorio.pontos_fortes == [] and relatorio.nota_geral == 8.0


def test_plano_e_guardado_entre_consultas(fabrica, cv, vaga):
    servico, modelo = fabrica("Olá! Estas são as perguntas.", rascunho_plano())
    id_sessao, _ = servico.iniciar(vaga, cv)
    primeiro = servico.plano(id_sessao)
    chamadas = modelo.chamadas
    assert servico.plano(id_sessao) is primeiro
    assert modelo.chamadas == chamadas
