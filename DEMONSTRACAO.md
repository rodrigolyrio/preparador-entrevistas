# Roteiro da demonstração (formando f01)

Tempo total: cerca de 8 minutos. Rodar no terminal, na pasta do projeto, com o ambiente virtual ativo
(`.venv\Scripts\activate.bat` no CMD). A chave do provedor fica no `.env`.

Atalho para os arquivos de entrada (kit): `C:\Users\diguu\Downloads\kit-ecossistema\exemplos\f01\`

## 1. Testes e verificador (1 min)

```
python -m pytest -q
carreira-verificar preparador_entrevistas --entrada <kit>\exemplos\f01\vaga_alvo.json <kit>\exemplos\f01\curriculo.json --saida saidas\f01\plano_preparacao_entrevista.json saidas\f01\relatorio_entrevista.json
```

Esperado: testes passando e "Aprovado" com 0 avisos.

## 2. Preparar a entrevista pela linha de comando (2 min)

```
python -m preparador_entrevistas.cli conversar --entrada <kit>\exemplos\f01\vaga_alvo.json <kit>\exemplos\f01\curriculo.json --saida saidas\f01\plano_demo.json
```

O coach lista as perguntas prováveis. Responder uma delas com base no currículo e digitar `/fim`
para gravar o plano. Mostrar que ele não aceita experiência inventada.

## 3. Simulação com avaliação (3 min)

```
python -m preparador_entrevistas.cli simular --entrada <kit>\exemplos\f01\vaga_alvo.json <kit>\exemplos\f01\curriculo.json --saida saidas\f01\relatorio_demo.json --perguntas 3
```

Mostrar a nota e o feedback de cada resposta e a dificuldade mudando (nota 8 ou mais sobe, 4 ou menos desce).
No final, abrir o relatório: notas por competência, nota geral, pontos fortes e recomendações.
As notas e médias são calculadas em código; a IA só avalia cada resposta e escreve o texto.

## 4. Rotas do contrato (2 min)

```
python -m preparador_entrevistas.cli servir
```

Abrir `http://localhost:7777/docs` e usar um único id de sessão:

1. `POST /contrato/iniciar`: colar o conteúdo de `casos_teste/f01_corpo_iniciar.json`. Copiar o `id_sessao`.
2. `POST /contrato/simulacao/{id_sessao}/iniciar`: corpo `{"numero_perguntas": 1}`.
3. `POST /contrato/simulacao/{id_sessao}/responder`: corpo `{"resposta": "Resposta de 2 ou 3 frases."}`.
4. `GET /contrato/resultado/{id_sessao}`: devolve o plano e o relatório juntos.

## Se algo falhar

- Erro 429 ou de limite de tokens da Groq: esperar um minuto, o sistema tenta de novo sozinho.
- Sem internet ou sem chave: mostrar as saídas prontas em `saidas/f01/` e rodar só o passo 1.
- Os arquivos `saidas/f01/` são a versão de segurança da demonstração.
