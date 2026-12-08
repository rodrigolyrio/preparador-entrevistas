"""Testes de F4/F5 em código (topicos.py) e do banco de perguntas. Não dependem do modelo de linguagem."""

import copy

from preparador_entrevistas import topicos as t


def _req(habilidade, nivel, obrigatorio):
    return {"descricao": f"{habilidade} {nivel}", "habilidade": habilidade, "nivel_minimo": nivel, "obrigatorio": obrigatorio}


VAGA_F01 = {
    "id_vaga": "vf01", "titulo": "Analista de Dados Júnior", "empresa": "Vértice Logística S.A.", "cidade": "Vitória - ES",
    "regime": "hibrido", "nivel": "junior", "descricao": "...",
    "requisitos": [
        _req("SQL", "intermediario", True), _req("Python", "basico", True), _req("Power BI", "intermediario", True),
        _req("Estatística", "basico", True), _req("Git", "basico", False), _req("Apache Airflow", "basico", False),
        _req("Inglês", "intermediario", False),
    ],
    "responsabilidades": [
        "Construir e manter painéis de indicadores de entregas",
        "Escrever consultas SQL para extração de dados",
        "Apoiar as áreas de operação na análise de desempenho",
    ],
}
CV_F01 = {
    "habilidades": [
        {"nome": "SQL", "nivel": "intermediario"}, {"nome": "Python", "nivel": "intermediario"},
        {"nome": "Estatística", "nivel": "intermediario"}, {"nome": "Power BI", "nivel": "basico"},
        {"nome": "Git", "nivel": "basico"}, {"nome": "Comunicação", "nivel": "intermediario"},
    ],
    "idiomas": [{"idioma": "Inglês", "nivel": "intermediario"}],
    "projetos": [{"nome": "Painel de indicadores de matrícula"}, {"nome": "Classificador de chamados"}],
    "experiencias": [{"cargo": "Bolsista de iniciação científica"}, {"cargo": "Monitora de Banco de Dados"}],
}


def _vaga(**mudancas):
    v = copy.deepcopy(VAGA_F01)
    v.update(mudancas)
    return {"vaga": v}


def test_topicos_com_curriculo_lacuna_primeiro():
    m = t.montar_material(_vaga(), CV_F01)
    assert [x.habilidade for x in m.topicos] == ["Power BI", "SQL", "Python", "Estatística", "Apache Airflow", "Git"]
    assert [x.motivo for x in m.topicos] == ["lacuna", "reforco", "reforco", "reforco", "lacuna", "reforco"]
    assert m.topicos[0].nivel_atual == "basico" and m.topicos[4].nivel_atual == "nenhum"
    assert all(len(x.perguntas_rapidas) == 2 for x in m.topicos)


def test_topicos_sem_curriculo_nada_e_presumido():
    m = t.montar_material(_vaga(), None)
    assert [x.habilidade for x in m.topicos] == ["SQL", "Python", "Power BI", "Estatística", "Git", "Apache Airflow"]
    assert {x.motivo for x in m.topicos} == {"reforco"}
    assert all(x.nivel_atual is None for x in m.topicos)


def test_idioma_e_comportamental_ficam_fora_dos_topicos():
    v = _vaga()
    v["vaga"]["requisitos"].append(_req("Comunicação", "intermediario", True))
    nomes = [x.habilidade for x in t.montar_material(v, CV_F01).topicos]
    assert "Inglês" not in nomes and "Comunicação" not in nomes


def test_limite_de_topicos():
    assert len(t.montar_material(_vaga(), CV_F01, max_topicos=3).topicos) == 3


def test_requisito_repetido_vira_um_topico_obrigatorio():
    v = _vaga(requisitos=[_req("SQL", "basico", False), _req("sql", "intermediario", True)])
    m = t.montar_material(v, None)
    assert [x.habilidade for x in m.topicos] == ["SQL"] and m.topicos[0].obrigatorio is True


def test_perguntas_rapidas_seguem_o_nivel_pedido():
    m = t.montar_material(_vaga(), CV_F01)
    power_bi = m.topicos[0]            # pedido: intermediário
    assert power_bi.perguntas_rapidas[0]["nivel"] == "intermediario"
    python = m.topicos[2]              # pedido: básico
    assert python.perguntas_rapidas[0]["nivel"] == "basico"


def test_habilidade_fora_do_banco_recebe_perguntas_genericas():
    v = _vaga(requisitos=[_req("Cobol", "basico", True)])
    topico = t.montar_material(v, None).topicos[0]
    assert topico.titulo == "Cobol: fundamentos exigidos pela vaga"
    assert len(topico.perguntas_rapidas) == 2 and all("Cobol" in p["pergunta"] for p in topico.perguntas_rapidas)


def test_vaga_sem_requisitos_estruturados_nao_quebra():
    m = t.montar_material(_vaga(requisitos=[]), None)
    assert m.topicos == [] and m.perguntas_ao_entrevistador and m.checklist


def test_perguntas_ao_entrevistador():
    p = t.montar_material(_vaga(), None).perguntas_ao_entrevistador
    assert len(p) == 6
    assert "Vértice Logística" in p[0]
    assert any("painéis de indicadores de entregas" in x for x in p)
    assert any("presenciais e remotos" in x for x in p)
    assert any("processo seletivo" in x for x in p)
    assert all(x.endswith("?") for x in p)


def test_perguntas_ao_entrevistador_sem_responsabilidades_e_nivel_pleno():
    p = t.montar_material(_vaga(responsabilidades=[], nivel="pleno", regime="remoto"), None).perguntas_ao_entrevistador
    assert len(p) == 4
    assert any("à distância" in x for x in p) and any("autonomia" in x for x in p)


def test_checklist_por_regime():
    remoto = " ".join(t.montar_material(_vaga(regime="remoto"), None).checklist)
    assert "câmera" in remoto and "trajeto" not in remoto
    presencial = " ".join(t.montar_material(_vaga(regime="presencial"), None).checklist)
    assert "trajeto até Vitória - ES" in presencial and "câmera" not in presencial
    hibrido = " ".join(t.montar_material(_vaga(regime="hibrido"), None).checklist)
    assert "câmera" in hibrido and "trajeto" in hibrido and "online ou presencial" in hibrido


def test_checklist_usa_so_o_que_esta_no_curriculo():
    com_cv = " ".join(t.montar_material(_vaga(), CV_F01).checklist)
    assert "Painel de indicadores de matrícula" in com_cv and "Classificador de chamados" in com_cv
    sem_cv = " ".join(t.montar_material(_vaga(), None).checklist)
    assert "Separar de 2 a 3 experiências" in sem_cv and "Painel de indicadores" not in sem_cv


def test_checklist_lista_obrigatorios_e_idioma():
    c = t.montar_material(_vaga(), CV_F01).checklist
    assert "requisitos obrigatórios: SQL, Python, Power BI, Estatística." in c[0]
    assert any("vocabulário técnico em Inglês" in x for x in c)
    assert any("caderno" in x for x in c)


def test_texto_para_coach():
    m = t.montar_material(_vaga(), CV_F01)
    curto = t.texto_para_coach(m)
    longo = t.texto_para_coach(m, com_referencia=True)
    assert "Power BI: " in curto and "[lacuna]" in curto and "CHECKLIST DO DIA" in curto
    assert "referência:" not in curto and "referência:" in longo
    assert len(curto) / 4 < 800


def test_pede_material():
    assert t.pede_material("Pode indicar tópicos técnicos para revisar?")
    assert t.pede_material("Monte o checklist do dia da entrevista")
    assert t.pede_material("Que perguntas posso fazer ao entrevistador?")
    assert t.pede_material("quais perguntas para o entrevistador eu levo?")
    assert not t.pede_material("Conte comigo, vou falar do meu projeto de monitoria")
    assert not t.pede_material("Aqui está a minha resposta para a primeira pergunta")


def test_completar_listas_sem_repetir_e_com_limites():
    topicos, perguntas, checklist = t.completar_listas(
        _vaga(), CV_F01,
        ["Funções de agregação e GROUP BY", "Kubernetes básico"],
        ["Como é o processo seletivo?", "Qual a stack usada pelo time?"],
        ["Revisar os projetos do currículo", "Testar câmera e microfone, se a entrevista for remota", "Levar um lanche"],
    )
    assert topicos[0].startswith("Power BI: ")                      # lacuna vem primeiro
    assert not any(x == "Funções de agregação e GROUP BY" for x in topicos)   # SQL já coberto pelo código
    assert "Kubernetes básico" in topicos and len(topicos) <= 8
    assert perguntas[0] == "Como é o processo seletivo?" and 4 <= len(perguntas) <= 6
    assert len({t.normalizar(p) for p in perguntas}) == len(perguntas)
    assert "Levar um lanche" in checklist and len(checklist) <= 12
    assert sum("câmera" in x for x in checklist) == 1               # o item do modelo repetia o do código


def test_completar_listas_com_listas_do_modelo_vazias():
    topicos, perguntas, checklist = t.completar_listas(_vaga(), None, [], [], [])
    assert len(topicos) == 6 and len(perguntas) == 6 and len(checklist) >= 8


def test_cobertura_obrigatorios():
    perguntas = [
        {"pergunta": "Como você calcularia a taxa em SQL?", "competencia": "SQL", "o_que_se_avalia": ""},
        {"pergunta": "Como criar uma medida no painel?", "competencia": "Power BI", "o_que_se_avalia": ""},
        {"pergunta": "Explique desvio padrão", "competencia": "Estatística", "o_que_se_avalia": ""},
    ]
    cobertura, faltando = t.cobertura_obrigatorios(_vaga(), perguntas)
    assert cobertura == 0.75 and faltando == ["Python"]
    perguntas.append({"pergunta": "Como limpar dados com pandas?", "competencia": "Tratamento de dados", "o_que_se_avalia": ""})
    assert t.cobertura_obrigatorios(_vaga(), perguntas) == (1.0, [])


# ----------------------------------------------------------------- banco de perguntas

def test_banco_estrutura():
    banco = t.carregar_banco()
    vistos = set()
    for e in banco["habilidades"]:
        assert [p["nivel"] for p in e["perguntas"]] == ["basico", "intermediario", "avancado"], e["habilidade"]
        assert all("?" in p["pergunta"] and p["resposta_referencia"] for p in e["perguntas"]), e["habilidade"]
        assert e["topico_revisao"]
        for a in e["aliases"]:
            assert a == t.normalizar(a), f"alias fora do padrão: {a}"
            assert a not in vistos, f"alias repetido entre habilidades: {a}"
            vistos.add(a)


def test_achar_entrada():
    b = t.carregar_banco()
    assert t.achar_entrada("API REST", b)["habilidade"] == "APIs REST"
    assert t.achar_entrada("SQL Server", b)["habilidade"] == "SQL"
    assert t.achar_entrada("Machine Learning com Python", b)["habilidade"] == "Machine Learning"
    assert t.achar_entrada("DAX", b)["habilidade"] == "DAX"
    assert t.achar_entrada("Power BI", b)["habilidade"] == "Power BI"
    assert t.achar_entrada("HTML", b) is None            # 'ml' não pode casar dentro de 'html'
    assert t.achar_entrada("Cobol", b) is None
