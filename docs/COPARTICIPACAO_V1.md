# Coparticipação no modelo canônico V1 — item e guia

Correção de modelagem e integração (não é funcionalidade nova de negócio). O W2Health
**recebe e analisa** a coparticipação já apurada pela operadora; **não calcula** a
coparticipação contratual, não reproduz o motor do sistema de origem e não valida se ela
foi corretamente cobrada.

## 1. Diagnóstico (antes da implementação)

Auditoria feita sobre o código em `main` (migration `a9b8c7d6e5f4`).

| Pergunta | Situação encontrada |
|---|---|
| Coparticipação só no item? | **Sim.** Única fonte: `eventos_assistenciais.valor_coparticipacao` (`Numeric(14,2)`, default 0). Nenhuma estrutura para valor da guia. |
| Valor consolidado por guia? | **Não suportado.** Um integrador com coparticipação só na guia teria de repeti-la nos itens (dupla contagem) ou distribuí-la (valor artificial por procedimento). |
| Identificador estável de guia e item? | Guia: `numero_guia` (opcional, desde a Consolidação V1). Item: `source_record_id`, único por tenant + conexão de origem (`uq_eventos_tenant_fonte_registro`). |
| Ausência × zero | **Indistinguíveis.** O mapping genérico e o TISS usam `default: 0` e a Silver faz `valor or 0`: "não informado" vira "zero". |
| Desconta da despesa líquida? | Sim, em ~15 consultas, sempre por evento: `valor_apresentado − valor_glosado − valor_coparticipacao` (Gold, investigação, completude, reconciliações, repositórios). |
| Pode descontar duas vezes? | Pela fórmula, não: ela não usa `valor_pago`. Mas **nada verifica a semântica** de `valor_pago`: se a origem informar o aprovado já líquido de coparticipação, a medida `despesa` (Σ `valor_pago`) fica líquida enquanto a documentação diz "antes da coparticipação", e a regra `coparticipacao_acima_permitido` compara com a base errada. Sem coparticipação de guia, não havia caminho de dupla contagem. Com guia, haveria (cabeçalho + itens). |
| Granularidade mostrada ao usuário? | Não. |
| Campos de coparticipação no plano? | `planos.tem_coparticipacao` e `planos.percentual_coparticipacao` (opcionais). O contrato `coparticipacao.yaml` e o `evento_assistencial.yaml` **mandavam derivar** `valor_pago × percentual` quando a origem não trouxesse; o código **nunca derivou** (só o gerador sintético usa o percentual para simular a origem). Contrato e código divergiam. |
| Histórico em reprocessamento? | Eventos: `COMPETENCIA_SNAPSHOT` por conexão (a competência reenviada substitui a anterior; o RAW guarda o arquivo). Sem fato de coparticipação próprio, ajustes e estornos de coparticipação só existiam como item com `natureza_lancamento`. |

Conclusões:

1. A estrutura de item pode ser **estendida** (marcar se o valor foi informado no item).
2. A guia **não cabe** no evento: `id_procedimento`, `id_prestador` e `tipo_atendimento` são
   obrigatórios, e uma linha de guia exigiria procedimento fictício. É necessária uma
   entidade financeira complementar, vinculada à guia.
3. Todas as consultas de despesa líquida precisam de **uma única base** que aplique a
   precedência guia × item. Corrigir consulta por consulta reabriria a dupla contagem.

## 2. Decisões de modelagem

| # | Decisão | Por quê |
|---|---|---|
| M1 | **Item**: estender o evento com `granularidade_coparticipacao` (`item` · `guia` · nula). O valor continua em `valor_coparticipacao`. | Distingue "zero apurado" de "não informado" sem tabela nova. Linhas antigas ficam nulas e se comportam como antes. |
| M2 | **Guia**: entidade complementar `coparticipacao_guia` (tabela `coparticipacoes_guia`), sem procedimento. | O evento exige procedimento, prestador e tipo; uma linha de guia exigiria procedimento fictício. |
| M3 | Chave da guia = tenant × conexão de origem × `numero_guia`. Chave do lançamento = tenant × conexão × `source_record_id`. | O código de guia não é global, nem entre tenants nem entre fontes. Ajuste e estorno têm identificador próprio. |
| M4 | Identificador do item = `source_record_id` do evento (já único por tenant × conexão). | Já existe e é estável. Não foi criada coluna `codigo_item_origem`. |
| M5 | Precedência aplicada num **único** lugar (`app/analytics/coparticipacao.py`, CTE `ev`), usado pela Gold, investigação, completude, reconciliações e repositórios. | Uma regra só; nenhuma consulta soma cabeçalho e itens por conta própria. |
| M6 | O canônico guarda `valor_pago` = aprovado **antes** da coparticipação. O mapping declara o que a origem manda (`financeiro.valor_pago`). | Uma convenção só; a origem líquida é normalizada na Silver e a outra semântica é bloqueada no DQ. |
| M7 | Plano: `tem_coparticipacao` e `percentual_coparticipacao` mantidos, **só informativos**. O contrato `coparticipacao.yaml` (que mandava derivar pelo percentual) foi descontinuado. | Não apagar dado histórico; a regra contratual pertence ao sistema da operadora. |
| M8 | Mapping `generic_operator` **v2** para o layout novo. A v1 segue válida. | Eventos ganham colunas obrigatórias no arquivo (`nr_guia`, `granularidade_copart`); a regra do repositório é: mudança incompatível = nova versão. |

Conceitos da especificação → nomes implementados: `granularidade_coparticipacao` (item:
coluna do evento; guia: a própria entidade), `codigo_guia_origem` → `numero_guia`,
`codigo_item_origem` → `source_record_id` do evento, `valor_coparticipacao` (mesmo nome),
`competencia_referencia` → `competencia`, `origem_dado` → linhagem (`source_system`,
`source_connection_id`, `ingestion_run_id`, `source_record_id`).

## 3. Convenção financeira

```
valor_apresentado     despesa bruta apresentada pelo prestador
valor_glosado         parcela glosada
valor_pago            APROVADO = apresentado − glosado, ANTES da coparticipação (não é caixa)
coparticipação        JÁ APURADA pela origem — item e/ou guia, pela precedência (§4)
despesa líquida       = apresentado − glosado − coparticipação (só na Gold)
```

- A despesa líquida **nunca usa `valor_pago`**: não há desconto duplo em nenhuma semântica.
- Origem com aprovado **antes** da coparticipação (`financeiro.valor_pago:
  antes_coparticipacao`, padrão): `valor_pago` é gravado como veio (`valor_pago_origem =
  informado`).
- Origem com aprovado **já líquido** (`liquido_coparticipacao`): a Silver soma de volta a
  coparticipação do item (`ajustado`). Se a coparticipação só existe na guia, a parcela do
  item é desconhecida, e o aprovado passa a ser apresentado − glosado (`derivado`).
- Semântica que não se confirma nos dados: nos itens com coparticipação, `valor_pago` tem de
  bater com apresentado − glosado. Se bater com a outra semântica → **ERROR**
  `semantica_valor_pago_divergente` (a carga é bloqueada, nada é calculado). Se não bater com
  nenhuma → WARNING `valor_pago_semantica_indeterminada`.
- **Apurado ≠ faturado ≠ recebido.** A coparticipação dos eventos/guias é a apurada. A
  faturada ao beneficiário é `fatura_item` com natureza `coparticipacao`; a recebida está em
  `recebimento`. A comparação apurado × faturado é só informativa
  (`coparticipacao_apurada_vs_faturada`, INFO). Nada presume que o apurado foi recebido.

## 4. Precedência guia × item

Situação por guia (tenant × fonte × `numero_guia`). Item "informado" = granularidade `item`,
ou granularidade nula e valor ≠ 0 (linhas anteriores à V1).

| Situação | Quando | Consolidado | Detalhe por procedimento | Sem item |
|---|---|---|---|---|
| sem guia | não há lançamento de guia | Σ itens | itens | 0 |
| `reconciliada` | todos os itens informados e Σ itens = guia (± R$ 0,01) | Σ itens | itens | 0 |
| `parcial` | parte dos itens informada e Σ informados entre 0 e a guia | guia | itens informados | guia − Σ informados |
| `guia` | nenhum item informado | guia | 0 | guia |
| `divergente` | todos informados e Σ ≠ guia, ou parcial acima da guia | guia | 0 (itens zerados no detalhe) | guia |
| `sem_itens` | guia sem item carregado (a DQ barra na carga) | guia | 0 | guia |

- Cabeçalho e itens **nunca** são somados como fatos independentes.
- A parte "sem item" vira uma **linha financeira da guia**, sem procedimento, prestador ou
  tipo, na competência do lançamento. Ela carrega beneficiário, contrato, plano e região só
  quando forem únicos entre os itens da guia, e a competência de apresentação dos itens
  (para a completude).
- **Indicadores consolidados** (total, sinistralidade, contrato, plano, faixa etária, sexo,
  região, beneficiário, investigação de escopo não-procedimento) **incluem** a linha da guia.
- **Indicadores de detalhe** (procedimento, grupo, especialidade, tipo de atendimento,
  prestador e as células da decomposição) **não incluem**. Por procedimento aparece só o
  que a origem apurou no item. A Gold expõe `coparticipacao_sem_item` e
  `guias_coparticipacao_divergentes`; a API de composição devolve os dois, e no recorte de
  detalhe um `aviso_coparticipacao`. A tela de composição mostra o aviso.
- A decomposição da investigação continua exata: a parte bruta vem das células por item, e
  a camada de coparticipação vem do total do escopo (que inclui a guia).

## 5. Pipeline e Data Quality

Carga: `coparticipacao_guia` entra depois dos eventos (`LOAD_ORDER`), com
`COMPETENCIA_SNAPSHOT` por conexão. A competência reenviada substitui a anterior; um
lançamento reenviado em outra competência substitui o seu registro. Reenviar o **mesmo**
pacote é reconhecido como duplicado e não reprocessa.

| Validação pedida | Regra | Severidade |
|---|---|---|
| existência da guia | `coparticipacao_guia_inexistente` (itens no lote ou já carregados pela mesma fonte) | ERROR |
| integridade das referências | FKs do evento (inalteradas) | ERROR |
| unicidade das chaves financeiras | `chave_duplicada` (lançamento repetido no lote; mantém o último) + índice único tenant × fonte × lançamento | WARNING / banco |
| granularidade declarada | vocabulário (`item`/`guia`) + `granularidade_coparticipacao_incoerente` | ERROR |
| coerência dos valores | `valor_negativo` (só estorno/ajuste/cancelamento), `coparticipacao_acima_permitido` | ERROR / WARNING |
| ausência de dupla contagem | `coparticipacao_sem_dupla_contagem` — recálculo independente em Python × Gold | FAIL bloqueia |
| reconciliação guia × itens | `coparticipacao_guia_divergente` (lote) + `coparticipacao_guia_vs_itens` (tudo carregado) | WARNING |
| detalhamento parcial | `coparticipacao_guia_parcial` | INFO |
| consistência de competência | `coparticipacao_competencia_divergente` | WARNING |
| semântica do valor pago | `semantica_valor_pago_divergente` / `valor_pago_semantica_indeterminada` | ERROR / WARNING |
| isolamento por tenant | RLS `tenant_isolation` na tabela nova; CTE sempre filtrada pelo tenant | — |
| rastreabilidade | linhagem completa na tabela nova | — |

Ausência de coparticipação **não é erro**: item sem valor é não informado; guia sem
lançamento é guia sem coparticipação de guia.

## 6. Layout definitivo para o integrador (canônico, independente de ERP)

Formato do mapping de referência `generic_operator` v2: `;`, decimal com vírgula, datas
`dd/mm/aaaa`, competência `aaaa-mm`. Outro sistema (MV ou qualquer outro) entrega estes
mesmos campos canônicos pelo seu próprio mapping. Nenhum nome de tabela de ERP faz parte do
contrato.

**Granularidades aceitas**: ITEM (preferencial) e GUIA (alternativa); as duas podem coexistir
na mesma guia (a precedência do §4 decide).

**`evento_assistencial` — campos de coparticipação** (demais campos inalterados)

| Campo canônico | Tipo | Obrig. | Regra |
|---|---|---|---|
| `numero_guia` | string(60) | recomendado; obrigatório se houver coparticipação por guia | código da guia na origem; não global |
| `valor_coparticipacao` | decimal(14,2) | não | apurado pela origem para o item, inclusive 0; vazio = não informado |
| `granularidade_coparticipacao` | `item` · `guia` | não | `guia` = o valor está só na guia (item vazio/0); vazio = `item` se o valor veio |
| `valor_pago` | decimal | não | aprovado; semântica declarada em `financeiro.valor_pago` |

**`coparticipacao_guia`** (arquivo opcional `coparticipacoes_guia.csv` no v2)

| Campo canônico | Coluna v2 | Tipo | Obrig. | Regra |
|---|---|---|---|---|
| `source_record_id` | `id_lancamento` | string(120) | sim | id ESTÁVEL do lançamento; ajuste/estorno = novo id |
| `numero_guia` | `nr_guia` | string(60) | sim | precisa de ao menos um item da mesma fonte |
| `competencia` | `competencia` | mês | sim | mesma base analítica dos eventos |
| `valor_coparticipacao` | `vl_coparticipacao` | decimal(14,2) | sim | negativo só em estorno/ajuste/cancelamento |
| `natureza_lancamento` | `natureza` | `normal` · `estorno` · `ajuste` · `cancelamento` | não | vazio = normal |

- **Chaves**: item = tenant × fonte × `source_record_id`; lançamento de guia = tenant × fonte ×
  `source_record_id`; guia = tenant × fonte × `numero_guia`.
- **Relacionamento**: `coparticipacao_guia.numero_guia` → itens com o mesmo `numero_guia` da
  mesma fonte (1 guia : N itens : N lançamentos).
- **Competência**: a do lançamento. Diferente da de todos os itens = WARNING; o valor fica na
  competência do lançamento.
- **Carga**: por competência (snapshot da fonte). Reprocessar a competência substitui;
  reenviar um arquivo idêntico não reprocessa.
- **Precedência e reconciliação**: §4 e §5.
- **Valores ausentes**: item sem valor = não informado; guia sem lançamento = sem
  coparticipação de guia. Nenhum dos dois é erro.
- **Ajustes e estornos**: sempre lançamento próprio, nunca sobrescrevendo o original. A
  soma dos lançamentos da guia é o valor dela.
- **Exemplos válidos**: `data_platform/examples/layout_v1/eventos_coparticipacao.csv` e
  `coparticipacoes_guia.csv`. **Inválidos**: `data_platform/examples/layout_v1/invalidos/`
  (o que cada linha viola está no README dos exemplos). Os dois conjuntos são verificados por
  `backend/tests/test_coparticipacao_layout.py`.
- **Plano**: nenhum percentual de coparticipação é exigido. `tem_coparticipacao` e
  `percentual_coparticipacao` são opcionais e só informativos.

O layout continua **CANDIDATO — NÃO HOMOLOGADO** pelas divergências antigas D1–D4 e D7–D12
([MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md](MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md) §5). Esta
correção não abriu divergência nova e fechou a do contrato `coparticipacao` (derivação pelo
plano descrita, mas não implementada).

## 7. Relatório final

### 7.1 Diagnóstico inicial
Ver §1. Coparticipação só por item; "não informado" virava "zero"; nenhuma estrutura para guia;
contrato YAML descrevendo uma derivação pelo plano que o código nunca fez; semântica de
`valor_pago` sem verificação.

### 7.2 Entidades e campos
- **Nova**: `coparticipacao_guia` / `coparticipacoes_guia` (`numero_guia`, `competencia`,
  `valor_coparticipacao`, `natureza_lancamento` + linhagem; RLS; índice único tenant × fonte ×
  lançamento; índice por guia).
- **Evento**: `granularidade_coparticipacao`; índice tenant × fonte × guia.
- **Gold** (`agg_sinistralidade_competencia`): `coparticipacao_sem_item`,
  `guias_coparticipacao_divergentes`.
- **Plano**: sem mudança estrutural; percentual vira informativo.
- **Mapping**: chave `financeiro.valor_pago`; `generic_operator` **v2**.

### 7.3 Migration
`f5a6b7c8d9e0_coparticipacao_item_e_guia` (revisa `a9b8c7d6e5f4`). É aditiva: nenhuma linha
é apagada nem recalculada, e as migrations antigas não foram tocadas. Verificada com
`upgrade head`, `alembic check` (sem divergência), `downgrade -1` e `upgrade head` num banco
descartável.

### 7.4 Pipeline e cálculos
- Silver: derivação da granularidade; normalização do `valor_pago` pela semântica declarada;
  loader `coparticipacoes_guia` (snapshot por competência e fonte).
- DQ: 7 regras novas (§5). TISS deixa de declarar "0,00" apurado (passa a vazio = não informado).
- Gold, investigação (totais e série), completude, dimensões por contrato, reconciliação do
  pipeline e reconciliação financeira: todos leem a base única `ev`.
- Reconciliação: `coparticipacao_sem_dupla_contagem` (FAIL bloqueia), `coparticipacao_guia_vs_itens`
  (WARNING), `coparticipacao_apurada_vs_faturada` (INFO).
- API: `/analytics/sinistralidade/composicao` devolve `coparticipacao_sem_item`,
  `guias_coparticipacao_divergentes` e `aviso_coparticipacao` no recorte de detalhe.
  Prontidão: o sinal `coparticipacao` passa a aceitar item **ou** guia.
- Tela: o cartão "Composição da despesa assistencial" mostra quanto da coparticipação está
  só na guia e quantas guias divergem.

### 7.5 Cenários e testes
13 cenários (§ "Coparticipação V1" em [SYNTHETIC_DATA.md](SYNTHETIC_DATA.md)). Testes novos:
`test_cenarios_coparticipacao.py` (27, laboratório com gabarito à mão),
`test_pipeline_coparticipacao.py` (7, pipeline real: reprocessamento, ajuste, guia inexistente,
semântica, dois tenants), `test_coparticipacao_layout.py` (4, exemplos válidos e inválidos);
`test_rls.py` atualizado com a tabela nova.

**Suíte completa** no caminho oficial (`docker compose --profile test run --rm --build
backend-test`): **602 aprovados, 15 pulados (S3, como antes), 0 falhas**. Lint do backend
limpo. Frontend: typecheck, lint e build aprovados.

### 7.6 Compatibilidade
- Tenants sem coparticipação de guia: a base `ev` devolve exatamente os eventos. Despesa,
  sinistralidade, investigação e completude não mudam, e todos os testes anteriores passam
  sem alteração de valor.
- Linhas existentes: granularidade nula; valor diferente de zero é tratado como informado no
  item. Nenhum backfill.
- Mapping v1 e pacotes já em uso seguem funcionando. Na v1, coparticipação ausente continua
  virando 0 (`default: 0`). Recomenda-se migrar a fonte para a v2.

### 7.7 Documentos atualizados
COPARTICIPACAO_V1.md (novo), MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md, DATA_DICTIONARY.md
(regenerado), CANONICAL_DATA_MODEL.md, DATA_MODEL.md, DATA_CONTRACT.md, DATA_QUALITY.md,
RECONCILIACAO_FINANCEIRA_V1.md, MAPPING_FRAMEWORK.md, INTEGRATION_GUIDE.md,
CLIENT_ONBOARDING.md, SOURCE_MAPPING_TEMPLATE.md, CAPABILITY_READINESS.md,
MATRIZ_CAPACIDADES_DADOS_V1.md, SYNTHETIC_DATA.md, V1_ROADMAP.md (registro da decisão),
`data_platform/examples/layout_v1/README.md`; contratos `coparticipacao_guia.yaml` (novo),
`evento_assistencial.yaml`, `plano.yaml`; `coparticipacao.yaml` removido.

### 7.8 Pendências e limitações
1. **Guia divergente → vale a guia** (decisão técnica, conservadora). Confirmar com o negócio
   qual nível a operadora considera a fonte da verdade (P-C1).
2. Guia com itens de **mais de um beneficiário/contrato**: a parte sem item fica sem
   beneficiário (sai do agregado por beneficiário, com explicação na reconciliação) e cai em
   "não atribuído" no contrato.
3. Coparticipação **só de guia não aparece por prestador**, mesmo quando a guia tem um
   prestador só (tratada como detalhe do item).
4. A divergência guia × itens é checada no **lote** pela DQ; a situação autoritativa (tudo o
   que está carregado) é a da Gold e da reconciliação.
5. A guia precisa ter itens carregados **antes ou no mesmo pacote** (ordem de carga).
6. Faturado e recebido de coparticipação: só a comparação informativa com o apurado. Não há
   indicador de inadimplência de coparticipação.
7. Desempenho: com coparticipação de guia em volume real, medir a CTE `ev`
   (PERFORMANCE_BASELINE.md). Sem guia, o custo é nulo.
8. O extrator MV **não** foi desenvolvido (fora do escopo); ele deve entregar o layout do §6.
9. O layout segue **candidato — não homologado** (D1–D4, D7–D12).
10. Nada foi enviado ao repositório remoto (sem commit nem push).
