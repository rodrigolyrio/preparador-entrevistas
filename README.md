# Preparador de entrevistas (Módulo 5)

Trabalho prático de IA, IFES Serra 2026 (Prof. Sérgio Nery Simões), "Ecossistema de Agentes: do diploma ao primeiro emprego".
Grupo 5: Rodrigo, Myllena, Vinicius.

O módulo prepara o formando para a entrevista de uma vaga e simula a entrevista com avaliação por rubrica.

- **Entradas:** `VagaAlvo` (JSON ou texto colado, obrigatória) e `Curriculo` (opcional), mais a conversa com o formando.
- **Saídas:** `PlanoPreparacaoEntrevista` (da conversa de preparação) e `RelatorioEntrevista` (da simulação).

## Instalação

Pré-requisitos: Python 3.12 ou mais novo, Git e a pasta do kit do professor (`kit-ecossistema`), que traz o pacote
`carreira_contratos` (modelos dos documentos e os comandos `carreira-verificar` e `carreira-checar-entrega`).

```bash
python -m venv .venv
.venv\Scripts\activate.bat            # Linux/macOS: source .venv/bin/activate
pip install -e <KIT>/contratos
pip install -e ".[testes,groq]"
cp .env.exemplo .env                  # Windows: copy .env.exemplo .env
```

Preencha `MODELO_LLM` e a chave do provedor no `.env`. Nunca versionar esse arquivo. O modelo padrão é
`groq:openai/gpt-oss-120b` (camada gratuita da Groq). O roteiro completo para outro computador está em
[DEMONSTRACAO.md](DEMONSTRACAO.md).

## Linha de comando

```bash
# Preparar a entrevista (conversa no terminal; /fim grava o plano)
preparador-entrevistas conversar --entrada vaga.json curriculo.json --saida plano.json

# Simulação com avaliação (grava o relatório ao final)
preparador-entrevistas simular --entrada vaga.json curriculo.json --saida relatorio.json --perguntas 5

# Vaga colada como texto, em vez do JSON (F1); o id do formando vem do currículo ou de --id-formando
preparador-entrevistas conversar --vaga-texto vaga.txt --entrada curriculo.json --saida plano.json

# Servidor AgentOS com as rotas do contrato (http://localhost:7777/docs)
preparador-entrevistas servir
```

Códigos de saída: `0` sucesso; `2` erro de configuração ou de entrada; `3` o resultado da IA contém algo que não consta
nas fontes (checagem de fidelidade); `4` o provedor de IA não respondeu (por exemplo, limite de requisições).

## Servidor e rotas

`servir` inicia um **AgentOS** com os agentes `preparador-coach` e `preparador-entrevistador`. A interface gráfica
(https://os.agno.com, "Add new OS", endpoint `http://localhost:7777`) lista os agentes e as sessões e permite conversar
com o coach. As rotas do contrato são acrescentadas ao mesmo servidor e usam **um único `id_sessao`**:

1. `POST /contrato/iniciar`: corpo com `vaga_alvo` (JSON) **ou** `vaga_texto` (texto colado), e `curriculo` se houver
   (`id_formando` é exigido com `vaga_texto` quando não há currículo). Devolve `{"id_sessao", "mensagem"}`.
2. `POST /contrato/simulacao/{id_sessao}/iniciar`: começa a simulação na mesma sessão (`{"numero_perguntas": 5}`).
3. `POST /contrato/simulacao/{id_sessao}/responder`: `{"resposta": "..."}` devolve nota, feedback e a próxima pergunta.
4. `GET /contrato/resultado/{id_sessao}`: devolve `plano_preparacao_entrevista` e `relatorio_entrevista` (os que existirem).

Rotas auxiliares da simulação: `POST /contrato/simulacao/iniciar` (simulação avulsa, com entrada completa),
`GET /contrato/simulacao/{id_sessao}/historico`, `GET /contrato/simulacao/{id_sessao}/resultado` e
`GET /contrato/simulacao/sessoes`.

Erros: `404` sessão inexistente; `422` entrada inválida, relatório sem respostas ou resultado da IA que não passou na
checagem de fidelidade; `503` (com `Retry-After`) quando o provedor de IA falha depois das novas tentativas.

## Como funciona

Cinco agentes do Agno, todos com o mesmo modelo: **coach** (conversa de preparação), **extrator** (monta o plano),
**entrevistador** (faz as perguntas), **avaliador** (nota e feedback de cada resposta) e **sintetizador** (pontos fortes
e recomendações do relatório); mais o **leitor de vagas**, que transforma o texto colado em `VagaAlvo`.

O que é feito em **código**, e não pela IA: médias de notas por competência e geral, a regra de dificuldade
(nota 8 ou mais sobe um nível, 4 ou menos desce), a checagem de fidelidade (nenhuma experiência inventada), o
número de perguntas, as datas e os identificadores.

**Tópicos, perguntas ao entrevistador e checklist (F4 e F5):** são calculados em código por `topicos.py`. A escolha e a
ordem dos tópicos vêm da comparação entre os requisitos da vaga e o currículo, com perguntas rápidas do banco de
perguntas (`base_conhecimento/banco_perguntas.json`). O módulo completa essas listas no plano quando o modelo as deixa
curtas e entrega o material ao coach quando o formando o pede. Nada é afirmado sobre o formando além do que está no
currículo.

**Respostas inventadas:** se o modelo insiste em escrever, na resposta do formando, algo que ele não disse nem consta no
currículo, o plano mantém a pergunta e apaga só a resposta e o feedback dela, em vez de falhar.

O avaliador recebe somente a pergunta atual, a resposta atual e a rubrica (`base_conhecimento/rubrica_entrevista.md`);
não vê histórico nem notas anteriores e não considera atributos pessoais. O estado e o histórico das simulações ficam
em SQLite (`BANCO_SQLITE` no `.env`).

**Limite de requisições (429):** as chamadas ao modelo são repetidas até 3 vezes, com espera crescente (5, 10 e 20 s).
Se o provedor continuar falhando, o módulo devolve um erro claro (código 4 na linha de comando, 503 na API) em vez de
usar a mensagem de erro como se fosse resposta da IA.

## Verificação e testes

```bash
python -m pytest -q
carreira-verificar preparador_entrevistas --entrada casos_teste/f01/vaga_alvo.json casos_teste/f01/curriculo.json \
  --saida saidas/f01/plano_preparacao_entrevista.json saidas/f01/relatorio_entrevista.json
```

Os testes usam um modelo de linguagem roteirizado e não acessam a rede. Um teste adicional usa o kit quando a variável
`KIT_CAMINHO` aponta para a pasta dele; sem ela, ele é pulado.

## Casos de teste e métricas

`casos_teste/casos.json` tem 23 casos com o resultado esperado, escritos antes da execução. Detalhes em
`casos_teste/README.md`. Os comandos abaixo rodam dentro do ambiente virtual e usam o kit do professor:

```bash
python casos_teste/executar_casos.py --kit caminho/do/kit --so-codigo   # sem chave de API (CT05 a CT08)
python casos_teste/executar_casos.py --kit caminho/do/kit               # todos os casos (usa MODELO_LLM do .env)
python casos_teste/calcular_metricas.py casos_teste/resultados/<tag>.json --md casos_teste/resultados/<tag>.md
```

A execução completa faz de 60 a 80 chamadas ao modelo. Os resultados ficam em `casos_teste/resultados/`.

## Estrutura

- `src/preparador_entrevistas/`: `servico.py` (agentes e regras), `api.py` (rotas e AgentOS), `cli.py`, `modelos.py`,
  `notas.py`, `fidelidade.py`, `topicos.py`, `metricas.py`, `config.py`.
- `saidas/f01/`, `saidas/f02/`, `saidas/f03/`: saídas dos formandos do kit.
- `casos_teste/`: entradas de exemplo, os 23 casos de teste, o executor e o cálculo de métricas. `base_conhecimento/`: rubrica.
- `CHECKLIST.md`: andamento do grupo. `DEMONSTRACAO.md`: roteiro da demonstração.
