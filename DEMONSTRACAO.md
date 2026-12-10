# Demonstração do módulo 5 (formando f01)

Este roteiro funciona em qualquer computador com Windows. Em Linux ou macOS, veja as diferenças no fim.
A **Parte A** é feita uma vez, de preferência antes da aula (cerca de 10 minutos). A **Parte B** é a demonstração
(cerca de 8 minutos). Todos os dados usados são fictícios e já estão no repositório, em `casos_teste/f01/`.

## Parte A: preparar o computador (uma vez)

**O que precisa ter:** internet, uma conta do GitHub com acesso ao repositório e a chave da Groq (`GROQ_API_KEY`).
A chave nunca vai para o repositório. Gere uma nova em https://console.groq.com/keys ou copie o `.env` de um
computador do grupo por um meio privado.

1. **Instalar o Python 3.12 ou mais novo** (https://www.python.org/downloads/). Na instalação, marque
   **Add python.exe to PATH**. Instalar também o **Git** (https://git-scm.com/downloads).
2. **Baixar o kit do professor** e extrair a pasta (zip `kit-ecossistema`) em qualquer lugar. Anotar o caminho,
   por exemplo `C:\kit-ecossistema`. Daqui em diante ele aparece como `<KIT>`.
3. **Abrir o terminal (CMD)** e baixar o projeto:
   ```
   git clone https://github.com/rodrigolyrio/preparador-entrevistas
   cd preparador-entrevistas
   ```
   O Git abre uma janela para entrar no GitHub.
4. **Criar o ambiente virtual e ativar:**
   ```
   python -m venv .venv
   .venv\Scripts\activate.bat
   ```
   Deve aparecer `(.venv)` no começo da linha.
5. **Instalar o pacote de contratos do kit e depois o projeto:**
   ```
   pip install -e <KIT>\contratos
   pip install -e ".[testes,groq]"
   ```
6. **Criar o arquivo `.env`:**
   ```
   copy .env.exemplo .env
   notepad .env
   ```
   Preencher `GROQ_API_KEY=` com a chave e salvar. Deixar `MODELO_LLM=groq:openai/gpt-oss-120b`.
7. **Conferir que está tudo certo:**
   ```
   python -m pytest -q
   ```
   Esperado: `passed`, com 1 teste pulado (ele só roda com a variável `KIT_CAMINHO`, e isso não atrapalha).

## Parte B: demonstração

Rodar sempre na pasta do projeto, com o `(.venv)` ativo.

### 1. Verificador do contrato (1 min)

```
carreira-verificar preparador_entrevistas --entrada casos_teste\f01\vaga_alvo.json casos_teste\f01\curriculo.json --saida saidas\f01\plano_preparacao_entrevista.json saidas\f01\relatorio_entrevista.json
```

Esperado: `Aprovado: saídas de preparador_entrevistas conformes ao contrato (0 aviso(s)).`

### 2. Preparar a entrevista pela linha de comando (2 min)

```
python -m preparador_entrevistas.cli conversar --entrada casos_teste\f01\vaga_alvo.json casos_teste\f01\curriculo.json --saida saidas\f01\plano_demo.json
```

O coach lista as perguntas prováveis da vaga. Responder uma delas com base no currículo e digitar `/fim`
para gravar o plano. Mostrar que o coach não aceita experiência inventada.

### 3. Simulação com avaliação (3 min)

```
python -m preparador_entrevistas.cli simular --entrada casos_teste\f01\vaga_alvo.json casos_teste\f01\curriculo.json --saida saidas\f01\relatorio_demo.json --perguntas 3
```

Cada resposta recebe nota e feedback, e a dificuldade da próxima pergunta muda (nota 8 ou mais sobe, 4 ou menos desce).
No final, abrir o relatório gerado: notas por competência, nota geral, pontos fortes e recomendações.
As notas e médias são calculadas em código; a IA só avalia cada resposta e escreve os textos.

As perguntas mudam a cada execução, mas os temas se repetem (SQL, Power BI, Python, estatística, Git, Airflow).
Responder em 2 ou 3 frases, com base no currículo da f01 (monitora de Banco de Dados e bolsista de iniciação
científica), sem inventar experiências.

### 4. Rotas do contrato (2 min)

Em um segundo terminal (com o `(.venv)` ativo, na pasta do projeto), iniciar o servidor:

```
python -m preparador_entrevistas.cli servir
```

**Forma rápida (recomendada):** em outro terminal, com o `(.venv)` ativo, na pasta do projeto:

```
python scripts\demo_rotas.py
```

O script faz as quatro chamadas abaixo com um único id de sessão e mostra o resultado de cada uma. A resposta usada na
simulação pode ser trocada com `--resposta "..."`.

**Forma manual:** abrir http://localhost:7777/docs no navegador e usar **um único id de sessão**:

1. `POST /contrato/iniciar`: clicar em **Try it out**, colar o conteúdo do arquivo `casos_teste\f01\corpo_iniciar.json`
   (abrir no Bloco de Notas, `Ctrl+A`, `Ctrl+C`) e **Execute**. Copiar o `id_sessao` da resposta.
2. `POST /contrato/simulacao/{id_sessao}/iniciar`: colar o id e usar o corpo `{"numero_perguntas": 1}`.
3. `POST /contrato/simulacao/{id_sessao}/responder`: mesmo id, corpo `{"resposta": "Resposta de 2 ou 3 frases."}`.
4. `GET /contrato/resultado/{id_sessao}`: mesmo id. Devolve o plano e o relatório juntos.

Para desligar o servidor: `Ctrl+C`.

## Se algo falhar

- **Erro 429 ou de limite de tokens da Groq:** esperar um minuto. O sistema tenta de novo sozinho.
- **Sem internet ou sem chave:** mostrar as saídas prontas em `saidas\f01\` e rodar só o passo 1.
- **`carreira-verificar` não encontrado:** o ambiente virtual não está ativo (rodar `.venv\Scripts\activate.bat`)
  ou o passo 5 da Parte A não foi feito.
- **Porta ocupada:** trocar `PORTA=7777` por outra no `.env` e abrir o `/docs` na porta nova.

## Linux e macOS

- Ativar o ambiente: `source .venv/bin/activate`.
- Copiar o `.env`: `cp .env.exemplo .env` e editar com qualquer editor.
- Nos comandos, trocar `\` por `/` nos caminhos (por exemplo `casos_teste/f01/vaga_alvo.json`).
