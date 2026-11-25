# Modelo Semântico W2Health — despesa × receita → por que a sinistralidade mudou

> 25/11/2026 · Revisado contra o código da `main` (Gold em `backend/app/seed/aggregate.py`,
> fórmulas em `backend/app/analytics/formulas.py` e `decomposicao_estrutural.py`).
> **Para quem:** quem constrói um extrator de origem (ex.: MV / DBAPS) e precisa saber
> *o que* entregar para *qual* resposta. O detalhe campo a campo está em
> [CANONICAL_DATA_MODEL.md](CANONICAL_DATA_MODEL.md) e no layout
> [W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md](W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md).

## 1. A ideia em uma tela

O produto cruza **dois fatos**: **despesa** (o que a operadora gastou com assistência) e
**receita** (o que ela faturou de contraprestação). Da razão sai a **sinistralidade**; das
**aberturas** sai a explicação de *onde* e *por que* ela mudou.

```
        DESPESA (evento_assistencial, 1 linha por item de conta)
                │   apresentado − glosado − coparticipação = despesa líquida
                ▼
  SINISTRALIDADE = despesa líquida / receita × 100        (bruta sempre exibida ao lado)
                ▲
                │
        RECEITA (receita_reconhecida  OU  receita por plano — nunca as duas somadas)

  Aberturas:  ONDE   → contribuição por dimensão (contrato, plano, prestador, procedimento…)
              POR QUÊ → despesa × receita · frequência × custo · efeitos estruturais
```

Tudo o mais (alertas, relatório mensal, benchmark, reajuste, planos de ação) **consome**
estas medidas. Não há outra fonte de número.

## 2. Fatos

| Fato | Entidade canônica | Grão | Papel |
|---|---|---|---|
| Despesa | `evento_assistencial` | 1 item de conta (guia × item) | numerador; todas as aberturas |
| Coparticipação da guia | `coparticipacao_guia` *(opcional)* | 1 lançamento por guia | só quando a origem apura a copart no cabeçalho, não no item |
| Receita | `receita_reconhecida` | lançamento × nível de atribuição | denominador; única fonte que permite sinistralidade por **contrato/empresa** |
| Receita (legada) | `receita` | competência × plano | denominador mínimo (operadora e plano) |
| Exposição | `beneficiario` (+ `vinculo_beneficiario`) | vida × período | vidas, PMPM, perfil etário, frequência |
| Preço contratado | `preco_contratado` *(opcional)* | prestador × procedimento × vigência | única evidência de "reajuste de tabela" |

Faturado (`fatura`, `fatura_item`) e recebido (`recebimento`) são **informativos**: aparecem
na transparência da receita, mas não entram na sinistralidade.

## 3. Medidas

### 3.1 Despesa

| Medida | Definição | Campos de origem |
|---|---|---|
| `despesa_bruta` | Σ `valor_apresentado` | evento |
| `glosas` | Σ `valor_glosado` | evento |
| `valor_pago` | apresentado − glosado = **aprovado, antes da coparticipação** | evento (se a origem manda líquido de copart, declarar no mapping: `financeiro.valor_pago`) |
| `coparticipacao` | valor **já apurado pela origem**, por item e/ou guia — precedência única em `analytics/coparticipacao.py` | evento / `coparticipacao_guia` |
| `despesa_liquida` | bruta − glosa − coparticipação | derivada na Gold |
| `eventos` | nº de itens | evento |

O W2Health **não calcula** coparticipação. `plano.percentual_coparticipacao` é só
informativo; nada é derivado dele.

### 3.2 Receita

| Medida | Definição |
|---|---|
| `receita` | por competência: **reconhecida** (lançamentos não estimados) se houver, senão **legada por plano** |
| `fonte_receita` | `reconhecida` · `legada_plano` · `sem_receita` |
| `receita_status` | `divergente` quando as duas fontes existem e diferem > R$ 0,01 → **a sinistralidade da competência não é publicada** e a carga é reprovada |
| `receita_atribuida_contrato` | reconhecida com nível `contrato_plano` ou `contrato` |
| `cobertura_receita_contratual` | atribuída a contrato ÷ receita reconhecida |

Sem rateio: receita de empresa sem detalhamento por contrato **não** é distribuída entre os
contratos.

### 3.3 Razões e exposição

| Medida | Definição |
|---|---|
| `sinistralidade_liquida` | despesa líquida / receita × 100 (0 se receita ≤ 0) |
| `sinistralidade_bruta` | despesa bruta / receita × 100 |
| `acumulado_12m` | Σ despesa 12m / Σ receita 12m × 100 (nulo se houver competência divergente na janela) |
| `variacao_pp` | S₁ − S₀ (MoM ou YoY) |
| `beneficiarios_ativos` / exposição | vidas pelo vínculo vigente no 1º dia da competência |
| `custo_pmpm` | despesa líquida / vidas |
| `receita_media_beneficiario` | receita / vidas |

**Sinistralidade de contrato** só existe com `receita_reconhecida` atribuída ao contrato e
`receita_status = ok`. Caso contrário o contrato mostra despesa, PMPM e concentração, com o
motivo: `sem_receita_atribuida` · `receita_divergente` · `receita_empresa_sem_detalhamento`.

## 4. Dimensões ("onde")

As 10 dimensões de abertura (`DIMENSOES` em `backend/app/models/analytics.py`):

| Dimensão | De onde vem | Observação |
|---|---|---|
| `contrato` | `evento.id_contrato` = vínculo **vigente na data do evento** | sem vínculo → `nao_atribuido` (nunca o contrato atual) |
| `plano` | `evento.id_plano`, mesma regra | idem |
| `prestador` | `evento.prestador_codigo` (executante) | |
| `procedimento` | `evento.procedimento_codigo` | |
| `especialidade` | `evento.especialidade_codigo` → senão a do procedimento | |
| `grupo_despesa` | `procedimento.grupo_procedimento` | ausente → `nao_informado` |
| `tipo_atendimento` | `evento.tipo_atendimento` | consulta · exame · terapia · pronto_socorro · internacao · cirurgia · opme |
| `regiao` | cidade/UF do **beneficiário** | |
| `faixa_etaria` | `beneficiario.data_nascimento` | hoje fixada na 1ª competência carregada, não por competência (divergência D12) |
| `sexo` | `beneficiario.sexo` | |

Fora das 10, usadas na investigação: **empresa** (via `empresa_contrato`), **rede**
(`estabelecimento_codigo`, `prestador_solicitante_codigo`) e **beneficiário** (concentração).

As dimensões de **detalhe do item** (grupo_despesa, tipo_atendimento, especialidade,
procedimento, prestador) não recebem a coparticipação apurada só na guia. Ela entra no
total, no contrato, no plano e no beneficiário.

## 5. Aberturas ("por quê")

Todas são **identidades exatas**: os efeitos somam a variação, sem resíduo escondido.

| # | Pergunta | Método | Precisa de |
|---|---|---|---|
| A1 | Subiu pela despesa ou caiu a receita? | ΔS = ΔD/R₀ + (D₁/R₁ − D₁/R₀) | despesa + receita |
| A2 | Qual componente financeiro? | efeitos bruta · −glosa · −copart · receita (linear, exato) | + glosa, copart |
| A3 | Onde cresceu? | contribuição de cada categoria da dimensão (R$ e % da variação) | dimensão no evento |
| A4 | Foi frequência ou custo médio? | bridge de Bennet (simétrico) ou Laspeyres por dimensão; especialidade/grupo/procedimento montados pelos procedimentos | `quantidade` |
| A5 | Quanto está concentrado? | top-k, Pareto, Gini por beneficiário e prestador | beneficiário, prestador |
| A6 | Algum prestador fora do padrão? | z-score do custo vs. pares da mesma especialidade | `prestador.especialidade_codigo` |
| A7 | É sazonal? | esperado sazonal × anômalo | ≥ 13 competências |
| A8 | Decomposição estrutural completa | população · perfil etário · frequência · mix de procedimentos · mix de prestadores · intensidade · preço contratual · custo unitário não explicado · não comparável · glosa · copart (Shapley; com 2 fatores é o Bennet) | exposição, faixa etária, `quantidade`; `preco_contratado` para separar **preço contratual** |

Sem `preco_contratado` nos dois períodos, o sistema diz "custo unitário observado", nunca
"reajuste". As conclusões vêm marcadas **FATO / HIPÓTESE / INVESTIGAR**.

## 6. O que o extrator precisa entregar, por nível de resposta

| Nível | Entidades | Libera |
|---|---|---|
| **1 — mínimo** | especialidade, plano, contrato, plano_contrato, prestador, procedimento, beneficiario, **evento_assistencial**, **receita** (por plano) | A1–A7 para a operadora e por plano; contrato só com despesa |
| **2 — contratual** | + **receita_reconhecida** atribuída a contrato; + `vinculo_beneficiario` | sinistralidade por contrato; despesa histórica no contrato certo |
| **3 — empresa** | + empresa, empresa_contrato | sinistralidade por empresa |
| **4 — explicação de preço** | + preco_contratado | efeito "preço contratual" separado de "custo unitário" |
| opcional | coparticipacao_guia; fatura / fatura_item / recebimento | copart quando só existe no cabeçalho; faturado × recebido |

Campos do evento que mais pesam na qualidade da resposta: `source_record_id` estável,
`numero_guia`, `competencia` (registrar se é a do atendimento ou a do pagamento: **muda os
números**), `quantidade`, `valor_apresentado`, `valor_glosado`, `valor_pago` (declarar a
semântica), `valor_coparticipacao` + `granularidade_coparticipacao`, `tipo_atendimento`.

## 7. Decisões de semântica a registrar por cliente (onboarding)

1. **Competência do evento**: data do atendimento ou do pagamento/conta.
2. **Fonte da receita**: reconhecida (contábil) ou por plano (legada). Não mandar as duas com
   valores diferentes para a mesma competência.
3. **`valor_pago` da origem**: antes ou depois da coparticipação.
4. **Coparticipação**: apurada por item, por guia ou pelos dois.
5. **Pseudonimização do beneficiário** antes do envio (nunca CPF/CNS em claro; código ≤ 16
   caracteres hoje: divergência D2 do modelo canônico).
