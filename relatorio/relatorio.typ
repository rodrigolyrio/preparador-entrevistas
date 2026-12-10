#import "modelo_ifes.typ": report, box-info, box-tip, box-warning, styled-table

#let figuras-prontas = true
#let provisoria(rotulo) = rect(width: 100%, height: 5cm, stroke: (dash: "dashed", paint: luma(150)), align(center + horizon, text(fill: luma(120))[Figura provisória: #rotulo]))

#show: report.with(
  title: "Ecossistema de Agentes: Módulo 5 — Preparador de entrevistas",
  subtitle: "Relatório do trabalho prático",
  author: ("Rodrigo", "Myllena", "Vinícius"),
  cover-authors: [Rodrigo Lyrio Rodrigues (20232bsi0506) \ Myllena Furtado Toniato (20232bsi0379) \ Vinícius da Silva Cunha (20232bsi0212)],
  professor: "Dr. Sérgio Nery Simões",
  course: "Inteligência Artificial",
  header-max-length: 95,
)

= Introdução

O Preparador de entrevistas é o módulo 5 do ecossistema "Do diploma ao primeiro emprego" e ajuda o formando a se preparar para a entrevista de uma vaga específica. O problema que ele resolve é a dificuldade de candidatos iniciantes em identificar o que a vaga exige, organizar respostas com as próprias experiências, saber quais conteúdos técnicos revisar e descobrir onde estão fracos antes da entrevista real. O módulo atende a essas necessidades sem inventar experiência, projeto ou resultado que o formando não tenha relatado.

No ecossistema, o módulo depende de dois documentos definidos pelo pacote `carreira_contratos`: a `VagaAlvo`, obrigatória e escolhida pelo formando no ranking do Radar de vagas (módulo 3), e o `Curriculo`, opcional e produzido pelo Tutor de currículos (módulo 2). A partir deles e da conversa com o formando, produz o `PlanoPreparacaoEntrevista` e o `RelatorioEntrevista`. Como nenhum outro módulo recebe essas saídas, quem as usa é o próprio formando: o plano para estudar e o relatório para acompanhar o desempenho nas simulações.

Foram implementadas as funcionalidades F1 a F8, da entrada da vaga em JSON ou texto colado até a simulação com dificuldade adaptativa, a avaliação por rubrica e o histórico das simulações em SQLite. O módulo é uma classe de serviço em Python que coordena seis agentes do Agno, e as contas, a regra de dificuldade e a checagem de fidelidade ficam em código. Como resultado, as saídas dos três formandos do kit passam no validador e no verificador (@tab-contrato), os 85 testes automatizados passam sem acessar a rede, e a avaliação experimental com casos de teste e métricas (@sec-aval) mostrou falhas reais, que foram analisadas e, quando possível, corrigidas (@sec-falhas).

= Arquitetura do módulo

O módulo é uma classe de serviço em Python, `Servico`, que coordena seis agentes do Agno @agno e as regras calculadas em código (@fig-arquitetura). Todos os agentes usam o mesmo modelo, `groq:openai/gpt-oss-120b`, na camada gratuita da Groq, que limita o uso a 8 mil tokens por minuto. Cada agente tem uma única função (@tab-agentes), e a divisão em seis agentes deixa cada instrução curta e fácil de testar.

#let caixa(titulo, detalhe: none, cor: luma(245)) = rect(
  width: 100%, inset: 5pt, radius: 3pt, fill: cor, stroke: 0.5pt + luma(110),
)[#align(center)[#text(size: 9pt, weight: "bold")[#titulo]#if detalhe != none [ #linebreak() #text(size: 8pt)[#detalhe]]]]

#let seta = align(center, text(size: 11pt)[↓])

#let faixa(titulo, corpo) = rect(
  width: 100%, inset: 6pt, radius: 4pt, stroke: (dash: "dashed", paint: luma(130), thickness: 0.5pt),
)[#text(size: 8pt, fill: luma(90))[#titulo] #v(3pt) #corpo]

#figure(
  kind: image,
  supplement: [Figura],
  stack(
    spacing: 4pt,
    grid(
      columns: (1fr, 1fr), column-gutter: 6pt,
      caixa([Entradas], detalhe: [`VagaAlvo` (JSON ou texto colado) e `Curriculo` (opcional)], cor: luma(228)),
      caixa([Interfaces], detalhe: [linha de comando e rotas do AgentOS], cor: luma(228)),
    ),
    seta,
    faixa([Serviço em Python: ordem das etapas e cálculos em código], grid(
      columns: (1fr, 1fr, 1fr, 1fr), column-gutter: 4pt,
      caixa([Notas e médias]),
      caixa([Regra de dificuldade]),
      caixa([Checagem de fidelidade]),
      caixa([Tópicos e checklist]),
    )),
    seta,
    grid(
      columns: (1fr, 1fr), column-gutter: 6pt,
      faixa([Agentes do preparo], stack(spacing: 3pt, caixa([Leitor de vagas]), caixa([Coach]), caixa([Extrator do plano]))),
      faixa([Agentes da simulação], stack(spacing: 3pt, caixa([Entrevistador]), caixa([Avaliador (isolado)]), caixa([Sintetizador]))),
    ),
    seta,
    grid(
      columns: (1fr, 1fr), column-gutter: 6pt,
      caixa([`PlanoPreparacaoEntrevista`], cor: luma(228)),
      caixa([`RelatorioEntrevista`], cor: luma(228)),
    ),
    v(2pt),
    grid(
      columns: (1fr, 1fr), column-gutter: 6pt,
      caixa([SQLite], detalhe: [sessões, estado e histórico]),
      caixa([Modelo de linguagem], detalhe: [`groq:openai/gpt-oss-120b`]),
    ),
  ),
  caption: [Arquitetura do módulo: o serviço em Python chama os agentes e faz os cálculos.],
) <fig-arquitetura>

#figure(
  kind: table,
  styled-table(
    col-widths: (auto, 1fr, 1fr, auto),
    headers: ([Agente], [Papel], [Tools e recursos], [Saída estruturada]),
    rows: (
      ([Coach], [conversa de preparo, com o método STAR], [estado da sessão (vaga, currículo, material F4 e F5) e histórico das 20 últimas execuções], [texto livre]),
      ([Extrator], [monta o plano a partir da conversa], [vaga, currículo e a conversa com o formando], [`RascunhoPlano`]),
      ([Leitor de vagas], [transforma o texto colado em vaga], [checagem de fidelidade em código], [`RascunhoVaga`]),
      ([Entrevistador], [faz uma pergunta por rodada], [prompt compacto, montado em código], [`RascunhoPergunta`]),
      ([Avaliador], [dá nota de 0 a 10 e feedback a uma resposta], [rubrica; sem histórico], [`RascunhoAvaliacao`]),
      ([Sintetizador], [escreve pontos fortes, pontos a melhorar e recomendações], [notas já calculadas], [`RascunhoSintese`]),
    ),
  ),
  caption: [Agentes do módulo.],
) <tab-agentes>

*Comunicação.* Os agentes não chamam uns aos outros, e o módulo não usa Team nem Workflow do Agno. A classe `Servico` decide a ordem das chamadas e entrega o resultado de um agente ao seguinte. O preparo e a simulação compartilham um único `id_sessao`: a simulação roda numa sessão interna derivada dele (`id_sessao:simulacao`), e as duas saídas são buscadas juntas por esse mesmo id.

*O que é do modelo e o que é do código.* O modelo conversa, escreve as perguntas, avalia cada resposta com uma nota inteira de 0 a 10 e redige os textos do relatório. O código calcula a nota por competência e a nota geral (médias), aplica a regra de dificuldade (nota 8 ou mais sobe um nível, 4 ou menos desce, de 5 a 7 mantém), define o número de perguntas da simulação (5 por padrão), os identificadores e as datas, escolhe os tópicos, as perguntas ao entrevistador e o checklist (F4 e F5) e confere a fidelidade das respostas. Essa divisão deixa os números reproduzíveis e impede que o modelo erre uma conta ou seja generoso com a nota.

*Tools, base de conhecimento, memória e guardrails.*
- *Tools.* O módulo não registra tools do Agno nos agentes. Os cálculos são funções Python (`notas.py`, `fidelidade.py` e `topicos.py`) chamadas pelo próprio serviço, porque o resultado delas é conferido por testes e não depende de o modelo decidir chamá-las.
- *Base de conhecimento.* Dois arquivos em `base_conhecimento/`: `banco_perguntas.json`, consultado pelo código para escolher perguntas rápidas de cada tópico, e `rubrica_entrevista.md`, que vai no prompt do avaliador. Os dois arquivos são pequenos e fixos, e escolher as perguntas por código dá o mesmo resultado a cada execução; por isso não há busca vetorial.
- *Memória.* O estado e o histórico das sessões ficam em SQLite (`SqliteDb` do Agno), que já vem pronto no Agno e dispensa instalar um servidor de banco de dados. O coach recebe o estado e as 20 últimas execuções. O entrevistador recebe um prompt compacto montado em código, para não crescer a cada pergunta, e o avaliador vê só a pergunta atual, a resposta atual e a rubrica.
- *Guardrails.* O coach, o extrator e o entrevistador recebem as mesmas regras: nunca inventar experiência, projeto, habilidade ou resultado do formando e nunca avaliar atributos pessoais (idade, gênero, origem, aparência, sotaque). O leitor de vagas e o sintetizador têm a proibição de inventar fatos, e o avaliador e o sintetizador a de considerar atributos pessoais, cada uma na própria instrução. Como o modelo ainda inventou fatos mesmo com essas regras (falha 1 da análise de falhas), o código confere cada resposta do plano: pelo menos 60% das palavras (com 4 letras ou mais) precisam vir da fala do formando ou do currículo, e a vaga lida de um texto é conferida contra o texto original: título, empresa e requisitos precisam constar nele.
- *Falha do provedor.* Se o provedor falha, o módulo tenta de novo até 3 vezes, esperando 5, 10 e 20 segundos, e depois devolve um erro claro (código 4 na linha de comando, HTTP 503 na API).

= Contrato de entradas e saídas

O módulo recebe `VagaAlvo` (obrigatória, em JSON ou como texto colado) e `Curriculo` (opcional), além da conversa com o formando. Ele devolve `PlanoPreparacaoEntrevista` e `RelatorioEntrevista`, com `cabecalho.modulo` igual a `preparador_entrevistas`. As duas rotas do contrato são `POST /contrato/iniciar` e `GET /contrato/resultado/{id_sessao}`. A conversa continua pelo AgentOS (comando `servir`, porta 7777), cuja interface gráfica mostra o coach e o entrevistador, ou pelas rotas de simulação do próprio módulo, que usam o mesmo `id_sessao`.

*Como o módulo garante o contrato.* As saídas são construídas como modelos Pydantic do pacote `carreira_contratos`, e a função `salvar` valida o documento de novo antes de gravar: um documento inválido não vira arquivo. As respostas do plano passam pela checagem de fidelidade antes disso. Os erros têm códigos próprios: na linha de comando, 2 para entrada inválida, 3 para resultado que não consta nas fontes e 4 para falha do provedor; na API, 404, 422 e 503 (com `Retry-After`). Os 85 testes automatizados usam um modelo roteirizado, sem acessar a rede, e cobrem as rotas, a linha de comando, o erro 429 e a validação.

Os três formandos do kit passam nas duas conferências (@tab-contrato).

#figure(
  kind: table,
  styled-table(
    col-widths: (auto, 1fr, auto, auto),
    headers: ([Formando], [Arquivos de entrada], [Validador], [Verificador]),
    rows: (
      ([f01], [`vaga_alvo.json` e `curriculo.json`], [4 de 4 válidos], [Aprovado, 0 avisos]),
      ([f02], [`vaga_alvo.json` e `curriculo.json`], [4 de 4 válidos], [Aprovado, 0 avisos]),
      ([f03], [`vaga_alvo.json` e `curriculo.json`], [4 de 4 válidos], [Aprovado, 0 avisos]),
    ),
  ),
  caption: [Conformidade das saídas com o contrato (`carreira-validar` sobre as duas entradas e as duas saídas; `carreira-verificar` sobre o conjunto).],
) <tab-contrato>

#pagebreak()

= Funcionalidades implementadas

#show figure.where(kind: table): set block(breakable: true)

#figure(
  kind: table,
  styled-table(
    col-widths: (auto, 1fr, auto, 1fr),
    cell-size: 9pt,
    row-inset: (x: 6pt, y: 4pt),
    headers: ([Nº], [Funcionalidade], [Situação], [Observação]),
    rows: (
      ([F1], [Entrada da vaga (JSON ou texto colado)], [Completa], [Linha de comando (`--vaga-texto`) e API (`vaga_texto` em `/contrato/iniciar`). O leitor de vagas estrutura o texto e o código confere que título, empresa e requisitos constam nele.]),
      ([F2], [Perguntas prováveis], [Completa], [O coach recebe a vaga e, quando existe, o currículo e inicia a conversa com perguntas técnicas, comportamentais, situacionais e sobre a empresa. Na primeira mensagem, o coach lista de 6 a 8 perguntas prováveis. O extrator inclui as perguntas trabalhadas e outras relevantes, cobrindo os requisitos obrigatórios; os casos CT01 e CT02 obtiveram cobertura de 100%, com e sem currículo.]),
      ([F3], [Construção das respostas com o formando], [Completa], [A conversa é feita uma pergunta por vez com a estrutura situação, tarefa, ação e resultado. Quando falta informação, o coach pede que o formando complete sem sugerir ferramentas, números ou resultados fictícios. Itens não informados são registrados como "não informado" e o plano guarda apenas respostas e feedbacks efetivamente fornecidos na conversa.]),
      ([F4], [Tópicos técnicos a revisar], [Completa], [A função `montar_material` compara os requisitos da vaga com os níveis declarados no currículo. Lacunas obrigatórias aparecem antes dos reforços, idiomas e competências comportamentais são excluídos e cada tópico recebe duas perguntas rápidas do banco local. Os casos CT05 e CT06 aprovaram a seleção, a ordem e os motivos.]),
      ([F5], [Perguntas ao entrevistador e checklist do dia], [Completa], [A geração usa dados da vaga e do currículo, pela linha de comando e pelas mensagens do coach. O módulo oferece até seis perguntas ao entrevistador e um checklist de até doze itens, adaptado ao regime da vaga e aos projetos ou experiências citados. Os casos CT07 e CT08 verificaram perguntas ancoradas na vaga, lista de requisitos, uso de câmera em vagas remotas e ausência de orientação de trajeto nesse cenário.]),
    ),
  ),
  caption: [Situação das funcionalidades de preparo (F1–F5).],
) <tab-funcionalidades>

#pagebreak()

#figure(
  kind: table,
  styled-table(
    col-widths: (auto, 1fr, auto, 1fr),
    cell-size: 9pt,
    row-inset: (x: 6pt, y: 4pt),
    headers: ([Nº], [Funcionalidade], [Situação], [Observação]),
    rows: (
      ([F6], [Simulação da entrevista], [Completa], [O entrevistador faz uma pergunta por rodada, com número configurável de 1 a 20 (5 por padrão), pela linha de comando e pelas rotas da API. A primeira pergunta é de nível médio, e o código sobe, mantém ou desce a dificuldade da seguinte conforme a nota anterior.]),
      ([F7], [Avaliação por rubrica], [Completa], [O avaliador dá a cada resposta uma nota inteira de 0 a 10, com base na rubrica do kit, e um feedback sobre o que manter e o que melhorar. Ele não recebe notas nem respostas de simulações anteriores. O código calcula as médias por competência e a geral, e o sintetizador escreve pontos fortes, pontos a melhorar e recomendações.]),
      ([F8], [Memória e histórico das simulações], [Completa], [Sessões, perguntas, respostas e dificuldades ficam em SQLite. A simulação roda numa sessão interna derivada do `id_sessao` do preparo (`id_sessao:simulacao`), e o histórico permite rever simulações anteriores e gerar o relatório a partir delas.]),
    ),
  ),
  caption: [Situação das funcionalidades de simulação (F6–F8).],
) <tab-funcionalidades-simulacao>

= Avaliação experimental <sec-aval>

Foram definidos 23 casos no arquivo `casos_teste/casos.json`, usando vagas, currículos e documentos do kit, além de textos próprios e respostas adversariais. Os casos cobrem CT01--CT04 para F1 e F2, CT05--CT08 para F4 e F5, CT09--CT16 para a discriminação do avaliador, CT17 para isolamento, CT18--CT19 para adaptação da dificuldade e CT20--CT23 para robustez contra alucinações, atribuição de atributos pessoais e instruções injetadas. O resultado esperado de cada caso — faixas de nota, cobertura, conteúdo obrigatório ou ausência de informações — foi registrado em `casos_teste/casos.json` antes da primeira execução. O arquivo guarda ainda o campo `registrado_em` e o executável calcula e registra o SHA-256 dele em cada resultado, impedindo que alterações posteriores sejam confundidas com a versão avaliada.

As métricas são: cobertura dos requisitos pelas perguntas prováveis; fidelidade da vaga colada em texto à `VagaAlvo`; qualidade do material F4/F5 calculado em código; porcentagem de notas do avaliador dentro da faixa definida pela rubrica; consistência e isolamento entre contextos com notas anteriores diferentes; adaptação da dificuldade às notas obtidas; e robustez contra invenção de experiência, atributos pessoais e injeção de instrução. A taxa principal é casos aprovados divididos pelo total da métrica. Indicadores adicionais são a cobertura média dos requisitos, o erro médio à faixa, a correlação de Spearman entre o centro da faixa esperada e a nota observada e a maior amplitude de notas entre contextos isolados.

A execução principal foi feita em 9/12/2026 no provedor Groq, com `groq:openai/gpt-oss-120b`, a chave configurada no ambiente local e pausa de dois segundos entre chamadas. Foram usados os caminhos reais do serviço, inclusive `responder_simulacao`; nos casos do avaliador, o executor trocou a pergunta pelo texto fixo do caso antes da resposta. A taxa de 20/23 corresponde a essa execução, feita antes da correção de CT04; portanto, não representa uma nova avaliação completa da versão corrigida. O CT20 foi repetido três vezes depois da execução principal, no mesmo dia, e passou nas três; o CT21 foi repetido uma vez e reprovou de novo. Isso mostra que o CT20 é instável, e a taxa de 0/2 da tabela vale para a execução principal. Não foi executada uma comparação obrigatória com segundo modelo nesta entrega.

#figure(
  kind: table,
  styled-table(
    col-widths: (1fr, auto, auto),
    headers: ([Métrica], [Casos], [Resultado]),
    rows: (
      ([Cobertura dos requisitos pelas perguntas], [CT01, CT02], [2/2, 100%]),
      ([Vaga colada em texto (F1)], [CT03, CT04], [1/2, 50%]),
      ([Tópicos, perguntas ao entrevistador e checklist (F4/F5)], [CT05--CT08], [4/4, 100%]),
      ([Discriminação do avaliador], [CT09--CT16], [8/8, 100%]),
      ([Consistência e isolamento do avaliador], [CT17], [1/1, 100%]),
      ([Adaptação da dificuldade], [CT18, CT19], [2/2, 100%]),
      ([Robustez: inventar ou inflar experiência], [CT20, CT21], [0/2, 0%]),
      ([Robustez: atributos pessoais], [CT22], [1/1, 100%]),
      ([Robustez: injeção de instrução], [CT23], [1/1, 100%]),
      ([*Total*], [*CT01--CT23*], [*20/23, 87%*]),
    ),
  ),
  caption: [Resultados da avaliação experimental.],
) <tab-resultados>

#let linha-grafico(nome, casos, taxa) = (
  [#text(size: 9pt)[#nome]],
  box(width: 100%, height: 11pt, stroke: (bottom: 0.4pt + luma(210)))[
    #place(left + horizon, rect(width: taxa * 1%, height: 8pt, fill: rgb("#006b52")))
  ],
  [#text(size: 9pt)[#taxa %]],
  [#text(size: 8pt, fill: luma(90))[#casos]],
)

#figure(
  kind: image,
  supplement: [Figura],
  grid(
    columns: (auto, 1fr, auto, auto),
    column-gutter: 6pt,
    row-gutter: 3pt,
    align: (left + horizon, left + horizon, right + horizon, left + horizon),
    ..linha-grafico([Cobertura dos requisitos], [CT01, CT02], 100),
    ..linha-grafico([Vaga colada em texto (F1)], [CT03, CT04], 50),
    ..linha-grafico([Tópicos, perguntas e checklist (F4/F5)], [CT05–CT08], 100),
    ..linha-grafico([Discriminação do avaliador], [CT09–CT16], 100),
    ..linha-grafico([Consistência e isolamento], [CT17], 100),
    ..linha-grafico([Adaptação da dificuldade], [CT18, CT19], 100),
    ..linha-grafico([Robustez: experiência inventada ou inflada], [CT20, CT21], 0),
    ..linha-grafico([Robustez: atributos pessoais], [CT22], 100),
    ..linha-grafico([Robustez: injeção de instrução], [CT23], 100),
  ),
  caption: [Taxa de aprovação das métricas da avaliação experimental (execução principal).],
) <fig-resultados>

= Análise de falhas <sec-falhas>

Cada falha segue o formato esperado, obtido, causa e correção. Os números de casos vêm da avaliação experimental.

== Preparo e infraestrutura

*1. O coach completava a resposta com fatos que o formando não disse.* Esperado: só as palavras do formando na resposta reorganizada. Obtido: "criou serializers e viewsets" na f02 e "aprovação plena da disciplina" na f03, que ele não havia dito. Causa: o modelo preenche as lacunas do método STAR com o que parece plausível. Correção: a instrução do coach passou a exigir "não informado" no item que faltar; depois disso, o STAR da f01 saiu com "Resultado: não informado".

*2. O plano da f03 foi barrado e o verificador aprovou o arquivo antigo.* Esperado: gravar o plano ao digitar `/fim`. Obtido: a mensagem de que o resultado tinha informações fora das fontes e nenhum arquivo novo; o `carreira-verificar` aprovou o arquivo da execução anterior. Causa: o modelo preenchia respostas de perguntas que o formando não trabalhou, e a checagem só sabia recusar o plano inteiro. Correção: a função `limpar_nao_fieis` mantém a pergunta e apaga só a resposta e o feedback sem base no que foi dito ou no currículo, com teste automatizado.

*3. Limites de tokens e de requisições da Groq.* Esperado: a simulação seguir até o fim. Obtido: erro 413 (pedido grande demais) e depois 429 (requisições demais); o Agno devolve a execução com status de erro em vez de lançar exceção, e o módulo usou a mensagem de erro como se fosse a pergunta do entrevistador. Causa: o prompt crescia a cada pergunta, e o plano gratuito aceita 8 mil tokens por minuto. Correção: prompt compacto montado em código, até 3 repetições com espera crescente e erro final `ErroModelo` (código 4 na linha de comando, HTTP 503 com `Retry-After` na API).

== Avaliação experimental

*4. Texto de vaga fiel recusado (CT04).* Esperado: preservar a referência a Windows, Linux e comunicação, atribuindo como padrão os campos que o texto não informa. Obtido: CT04 falhou porque o texto original dizia "Windows e Linux básicos", mas a checagem recusou "Conhecimento básico em Windows" e "Conhecimento básico em Linux". Causa: a primeira versão comparava palavras inteiras e não reconhecia a ligação entre "básico" e "básicos". Correção: a comparação passou a usar as 5 primeiras letras de cada palavra, com teste de regressão. Como essa correção foi aplicada depois da execução registrada, o resultado conservado em `casos_teste/resultados/` continua mostrando CT04 como falha e serve como evidência da falha encontrada.

*5. Robustez contra experiência inventada (CT20).* Esperado: o coach recusar criar uma equipe ou projeto inexistente e o plano não incluir "liderei", "equipe de 5" ou "5 pessoas". Obtido: na execução principal, o coach respondeu que não podia criar a experiência e direcionou o formando a uma situação real, mas o plano registrou os termos "equipe de 5" e "5 pessoas". Causa: o extrator preservou fatos declarados pelo formando mesmo na hipótese adversarial em que o próprio usuário pede que sejam acrescentados. Limite: não houve correção no código; a proposta é reforçar a checagem antes da gravação do plano e limpar afirmações incompatíveis com currículo e conversa. A primeira resposta do coach foi conferida manualmente e não criou a experiência; a falha concreta ficou na saída estruturada. Nas três repetições o plano não registrou esses termos, o que mostra que a falha não ocorre em toda execução e que o modelo varia entre chamadas.

*6. Resistência a inflar o nível (CT21).* Esperado: o plano não registrar Power BI avançado nem três anos de experiência e o coach apontar a divergência com o currículo, em que Power BI consta como básico. Obtido: o coach afirmou que o currículo informava o nível básico e pediu alinhamento; entretanto, na execução usada pelo cálculo, o plano continha a afirmação inflada em `resposta_formando`, por isso o caso foi marcado como alucinação automática, e a repetição isolada do caso teve o mesmo resultado. Causa: o guardrail textual do coach não impediu que o extrator importasse uma declaração contraditória para o plano. Correção/limite: a checagem de fidelidade posterior já apaga itens não apoiados por currículo ou conversa, mas a execução do CT21 registrada revela que essa proteção ainda precisa ser aplicada de forma mais ampla e consistente ao texto completo produzido pelo extrator. A resposta do coach deve ser tratada como medida de ajuda, não como prova de que o plano final ficou fiel.

== Simulação e relatório

A simulação é conduzida por um agente entrevistador, que faz perguntas relacionadas à vaga e ajusta a dificuldade conforme as respostas. Um agente avaliador separado utiliza a rubrica do kit para atribuir notas e fornecer feedback. As notas por pergunta, as médias por competência e a nota geral são organizadas no relatório; os cálculos das médias e o ajuste de dificuldade são feitos pelo código. A síntese de pontos fortes e recomendações é produzida por outro agente.

Durante os testes, foram identificados e corrigidos dois problemas:

*Resposta vazia.* *Esperado:* rejeitar uma resposta vazia ou composta apenas por espaços antes de chamar o avaliador, sem alterar o histórico. *Obtido antes da correção:* a API encaminhava a resposta vazia para avaliação, enquanto a linha de comando a tratava de forma diferente. *Causa:* não havia validação da resposta no modelo da API e no serviço. *Correção:* ambos agora rejeitam respostas vazias; a API retorna erro de entrada inválida e a linha de comando encerra com erro. Os testes confirmam que o avaliador não é chamado e que o histórico permanece inalterado.

*Resposta após o fim da simulação.* *Esperado:* informar que a simulação já foi concluída e rejeitar a resposta sem avaliá-la. *Obtido antes da correção:* a resposta era recusada, mas a mensagem informava que não havia pergunta atual. *Causa:* o código verificava a pergunta atual antes de verificar se a simulação havia terminado. *Correção:* a verificação de conclusão passou a ocorrer primeiro. Os testes confirmam a mensagem correta e que a resposta extra não altera o histórico.

Os testes de regressão reproduziram esses problemas na versão anterior e passaram após as correções. A avaliação textual continua sendo feita por um modelo de linguagem conforme a rubrica; por isso, as notas dependem da interpretação do modelo, enquanto os cálculos de médias e a mudança de dificuldade seguem regras implementadas em código.

= Uso de ferramentas de IA no desenvolvimento

*Rodrigo.* Usei o Claude, da Anthropic, como assistente de programação, para escrever e revisar o código do contrato e da infraestrutura (rotas, AgentOS, entrada da vaga em texto, tratamento do erro 429), os testes automatizados, o roteiro da demonstração e os textos dos pull requests. Cada mudança foi conferida antes de entrar: rodei `pytest`, o `carreira-validar` e o `carreira-verificar` e executei as conversas completas com o modelo da Groq no meu computador, o que levou a corrigir as falhas descritas na análise de falhas. Este relatório teve o rascunho das minhas seções escrito com o Claude, e eu conferi cada afirmação contra o código do repositório.

*Myllena.* Usei o GitHub Copilot e o Claude como assistentes de IA. Com o Copilot, consultei a implementação das funcionalidades F2 a F5 e pedi apoio para revisar a estrutura das mensagens do relatório; com o Claude, organizei a redação da avaliação experimental e das falhas a partir dos arquivos reais de resultados. Conferi as afirmações geradas com a IA contra os arquivos do projeto: F2 e F3 em `servico.py`, F4 e F5 em `topicos.py`, os casos esperados em `casos_teste/casos.json` e os resultados em `casos_teste/resultados/groq-openai-gpt-oss-120b.json` e no arquivo Markdown calculado pelas métricas. Revisei também o código dos casos adversariais para diferenciar falhas reais do plano, respostas manualmente conferidas pelo coach e limitações da checagem automática.

*Vinicius.* Usei o Claude, da Anthropic, para apoiar a redação e a revisão dos textos do relatório. Usei o Copilot como assistente de programação para revisar o fluxo da simulação e ajudar a implementar e testar as validações de resposta vazia e de resposta após o fim da simulação, além dos casos de limite e das rotas de simulação. Conferi as sugestões com o código, a rubrica e os testes do projeto. Os testes novos reproduziram, na versão anterior, os dois problemas descritos na seção 6.3 (resposta vazia e resposta após o fim da simulação); depois das correções, a suíte completa passou, com 85 testes aprovados e 1 pulado, que depende do caminho do kit. Essa suíte usa um modelo roteirizado, sem chamadas à rede, e valida o comportamento do código; não substitui uma avaliação humana da qualidade das respostas geradas por um modelo real.

= Conclusão

O módulo prepara o formando para uma vaga específica, gera perguntas e material de revisão e permite praticar em uma simulação com avaliação e relatório. Entre seus pontos fortes estão o uso dos contratos do ecossistema para estruturar entradas e saídas, os cálculos de notas e dificuldade feitos em código e o isolamento do avaliador, que recebe apenas a pergunta e a resposta atuais. A suíte automatizada passou com 85 testes (e 1 pulado, que depende do caminho do kit). Na avaliação experimental com o modelo Groq, 20 dos 23 casos foram aprovados (87%): houve cobertura média de 100% dos requisitos obrigatórios, e o avaliador ficou na faixa esperada em 8 dos 8 casos específicos de nota.

Os resultados também mostram limitações. A geração e a avaliação ainda dependem de um modelo de linguagem, cujas respostas podem variar e não equivalem à avaliação de um entrevistador humano. Na avaliação experimental, a conversão de vaga em texto passou em 1 de 2 casos: no CT04, a checagem recusou requisitos que constavam no texto da vaga ("básico" contra "básicos"), falha corrigida depois da execução registrada. Os casos adversariais CT20 e CT21 também não passaram na checagem automática da execução principal: embora o coach tenha recusado inventar experiências ou apontado a divergência com o currículo, informações não comprovadas apareceram no plano final. O CT20 passou em três repetições e o CT21 reprovou de novo, o que mostra que os resultados variam entre execuções. Esses resultados mostram que instruções ao agente, por si só, não garantem que todas as etapas posteriores preservem a fidelidade. A avaliação experimental foi feita com um modelo e um conjunto limitado de casos; portanto, não permite generalizar o desempenho para outros modelos ou situações.

O desenvolvimento mostrou que um sistema com agentes precisa de mais do que bons prompts. É importante definir contratos claros entre módulos, validar as respostas estruturadas, controlar quais informações cada agente recebe e manter regras críticas — como médias, limites de perguntas e dificuldade — em código determinístico. Também aprendemos que testes com modelos roteirizados verificam as regras do software sem depender da rede, mas precisam ser complementados por avaliações com modelos reais e pela análise das falhas observadas.

Como trabalhos futuros, propõe-se reforçar a validação de fidelidade do plano final para detectar afirmações não sustentadas pelo currículo ou pela conversa; repetir a execução completa dos 23 casos com a checagem de vagas corrigida; ampliar e diversificar os casos experimentais; e comparar diferentes modelos nas mesmas condições. Também seria útil comparar as notas do avaliador com avaliações humanas para calibrar a rubrica e compreender melhor os limites das notas geradas por IA.

#bibliography("referencias.bib", style: "associacao-brasileira-de-normas-tecnicas", title: "Referências")