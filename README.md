# Preparador de entrevistas (Módulo 5)

Trabalho prático de IA, IFES Serra 2026 (Prof. Sérgio Nery Simões). Grupo 5: Rodrigo, Myllena, Vinicius.

## Instalação

```bash
python -m pip install -e ".[testes]"
cp .env.exemplo .env
```

Preencha `MODELO_LLM` e a chave do provedor no arquivo `.env`. Nunca versionar esse arquivo.

## Linha de comando

Preparar a entrevista:

```bash
preparador-entrevistas conversar --entrada vaga.json curriculo.json --saida plano.json
```

Executar uma simulação curta:

```bash
preparador-entrevistas simular --entrada vaga.json curriculo.json --saida relatorio.json --perguntas 5
```

Iniciar a API:

```bash
preparador-entrevistas servir
```

A documentação fica disponível em `http://localhost:7777/docs`.

## Rotas de simulação

- `POST /contrato/simulacao/iniciar`
- `POST /contrato/simulacao/{id_sessao}/responder`
- `GET /contrato/simulacao/{id_sessao}/historico`
- `GET /contrato/simulacao/{id_sessao}/resultado`

O avaliador recebe somente a pergunta atual, a resposta atual e a rubrica. Ele não recebe histórico ou notas de simulações anteriores.

## Testes

```bash
python -m pytest -q
```
