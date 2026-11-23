"""Modelo de linguagem roteirizado: devolve respostas predefinidas, sem acessar a rede.

Permite testar agentes, rotas e linha de comando de forma determinística. Cada chamada ao modelo consome a próxima resposta da lista.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from agno.db.sqlite import SqliteDb
from agno.models.base import Model
from agno.models.response import ModelResponse

from carreira_contratos import Curriculo, VagaAlvo
from preparador_entrevistas.servico import Servico


@dataclass
class ModeloRoteirizado(Model):
    id: str = "roteirizado"
    name: str = "ModeloRoteirizado"
    provider: str = "teste"
    respostas: list = field(default_factory=list)
    chamadas: int = 0

    def invoke(self, *args, **kwargs):
        self.chamadas += 1
        texto = self.respostas.pop(0) if self.respostas else "Sem resposta roteirizada."
        return ModelResponse(role="assistant", content=texto)

    async def ainvoke(self, *args, **kwargs):
        return self.invoke()

    def invoke_stream(self, *args, **kwargs):
        yield self.invoke()

    async def ainvoke_stream(self, *args, **kwargs):
        yield self.invoke()

    def _parse_provider_response(self, response, **kwargs):
        return response

    def _parse_provider_response_delta(self, response):
        return response


CABECALHO = {"versao_contrato": "1.0", "modulo": "kit", "gerado_em": "2026-11-13T09:00:00-03:00", "id_formando": "t01"}


def rascunho_plano(resposta="Na monitoria de Banco de Dados eu ajudei colegas com consultas SQL."):
    return json.dumps({
        "perguntas": [
            {"pergunta": "Como você calcularia a taxa de entregas no prazo em SQL?", "tipo": "tecnica", "competencia": "SQL",
             "o_que_se_avalia": "Uso de agregações e agrupamentos.", "resposta_formando": resposta, "feedback": "Mencione o resultado."},
            {"pergunta": "Um gestor discorda do seu painel. O que você faz?", "tipo": "situacional", "competencia": "Comunicação",
             "o_que_se_avalia": "Postura diante de questionamentos.", "resposta_formando": None, "feedback": None},
        ],
        "topicos_revisao": ["GROUP BY e agregações", "Medidas DAX básicas"],
        "perguntas_ao_entrevistador": ["Quais indicadores a área acompanha hoje?"],
        "checklist": ["Revisar os projetos do currículo"],
    }, ensure_ascii=False)


@pytest.fixture
def cv() -> Curriculo:
    return Curriculo.model_validate({
        "cabecalho": CABECALHO,
        "dados_pessoais": {"nome": "Ana Teste", "email": "ana@exemplo.com", "cidade": "Serra"},
        "formacao": [{"curso": "Sistemas de Informação", "instituicao": "Ifes", "inicio": "2023-02", "situacao": "cursando"}],
        "experiencias": [{"cargo": "Monitora de Banco de Dados", "organizacao": "Ifes", "tipo": "monitoria", "inicio": "2025-03",
                          "atividades": ["Ajudar colegas com consultas SQL na monitoria de Banco de Dados"]}],
        "habilidades": [{"nome": "SQL", "categoria": "tecnica", "nivel": "intermediario", "evidencias": ["Monitoria de Banco de Dados"]}],
    })


@pytest.fixture
def vaga() -> VagaAlvo:
    return VagaAlvo.model_validate({
        "cabecalho": CABECALHO,
        "vaga": {"id_vaga": "vt01", "titulo": "Analista de Dados Júnior", "empresa": "Vértice Logística", "cidade": "Vitória - ES",
                 "regime": "hibrido", "nivel": "junior", "descricao": "Painéis, SQL e Power BI.",
                 "requisitos": [{"descricao": "SQL intermediário", "habilidade": "SQL", "nivel_minimo": "intermediario", "obrigatorio": True},
                                {"descricao": "Power BI intermediário", "habilidade": "Power BI", "nivel_minimo": "intermediario", "obrigatorio": True}]},
    })


@pytest.fixture
def fabrica(tmp_path):
    def criar(*respostas):
        modelo = ModeloRoteirizado(respostas=list(respostas))
        return Servico(modelo, SqliteDb(db_file=str(tmp_path / "teste.db"))), modelo
    return criar
