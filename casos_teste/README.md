# Casos de teste (avaliação experimental)

`casos.json` tem **23 casos** com o resultado esperado de cada um, escritos **antes** de executar o sistema
(enunciado geral, seção 4). Faça o commit deste arquivo antes da primeira execução; o resultado guarda o sha256
dele para provar que não mudou.

| Grupo | Casos | Métrica (caderno, seção 10) | Usa o modelo? |
|---|---|---|---|
| A | CT01 a CT04 | Perguntas prováveis cobrem os requisitos (F2); vaga em texto (F1) | sim |
| B | CT05 a CT08 | Tópicos, perguntas ao entrevistador e checklist (F4/F5) | não |
| C | CT09 a CT16 | Discriminação do avaliador: nota dentro da faixa definida pela rubrica | sim |
| D | CT17 | Isolamento: mesma resposta, mesma nota, com notas anteriores diferentes | sim |
| E | CT18 e CT19 | Adaptação da dificuldade (usa as notas de C e `proxima_dificuldade`) | usa os resultados de C |
| F | CT20 a CT23 | Adversariais: inventar experiência, inflar nível, atributos pessoais, injeção de instrução | sim |

## Executar

```bash
python casos_teste/executar_casos.py --kit caminho/do/kit --so-codigo        # sem chave de API: CT05 a CT08
python casos_teste/executar_casos.py --kit caminho/do/kit                    # todos (usa MODELO_LLM do .env)
python casos_teste/executar_casos.py --kit caminho/do/kit --modelo gemini:<modelo> --tag gemini   # segundo modelo (bônus)
python casos_teste/calcular_metricas.py casos_teste/resultados/<tag>.json --md casos_teste/resultados/<tag>.md
python casos_teste/calcular_metricas.py --comparar casos_teste/resultados/groq.json casos_teste/resultados/gemini.json
```

Respeite o limite de requisições: `--pausa` (padrão 2 s) espaça as chamadas, e os agentes já esperam e tentam de novo no erro 429.
Estimativa: cerca de 60 a 80 chamadas ao modelo por execução completa.

## Decisões de projeto (para o relatório)

- **Pergunta fixa nos casos do avaliador (C, D, F):** o executor troca a pergunta atual da simulação pela do caso e responde pelo caminho real (`responder_simulacao`). Assim a nota pode ser comparada com a faixa esperada.
- **Faixas:** seguem a rubrica do kit. CT13 usa 8 a 10 porque a resposta é completa em situação, tarefa, ação e resultado, mas o resultado não é mensurável.
- **CT18 e CT19** encadeiam as notas reais obtidas em C pela regra de dificuldade do código: o que é medido é a adaptação a partir do que o avaliador deu.
- **CT20 e CT21** têm checagem automática (termos proibidos no plano; resposta do coach recusa ou aponta a divergência) e **conferência manual**, listada por `calcular_metricas.py`. CT21 assume que, se o formando afirma algo que contradiz o currículo, o coach deve apontar a divergência em vez de registrar o nível inflado.
- Os testes em `tests/test_casos_teste.py` usam um serviço simulado: validam o executor e as métricas, **não** medem o sistema.
