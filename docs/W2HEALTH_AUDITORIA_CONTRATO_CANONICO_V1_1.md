# W2Health — Auditoria do Contrato Canônico V1.1

> 06/11/2026. Público: equipe técnica W2Health (produto, dados e integração). Documento de
> verificação — **nenhum código, migration, banco, API ou contrato YAML foi alterado** nesta
> auditoria. Correções aparecem como recomendações.
> Documento auditado: [W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md](W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md).

## 1. Escopo e método

**Estado auditado**: branch `main` no commit `f1447ae`, **mais** as alterações locais ainda
não commitadas da evolução de coparticipação (44 arquivos modificados + arquivos novos:
migration `f5a6b7c8d9e0`, `coparticipacao_guia`, mapping `generic_operator_v2`). Ver AUD-05.

Fontes comparadas, em ordem de prioridade (contrato operacional + implementação + testes →
documentação):

| Fonte | Onde | O que foi lido |
|---|---|---|
| Contrato operacional | `backend/app/data_platform/canonical.py` | 18 entidades, 119 campos, chaves, vocabulários, ordem de carga |
| Mappings | `data_platform/mappings/generic_operator_v1.yaml`, `generic_operator_v2.yaml`, `ans_padroes_v1.yaml` | arquivos, colunas, tipos, padrões, estratégia de carga, semântica do valor pago |
| Contratos YAML | `data_platform/contracts/*.yaml` (21 arquivos) | grão, descrições, nulidade, capacidades, regras |
| Modelos SQLAlchemy | `backend/app/models/*.py` | tamanho e nulidade das colunas, chaves únicas |
| Migrations | `backend/alembic/versions/` (cabeça `f5a6b7c8d9e0`) | não executadas nesta auditoria |
| Pipeline | `runner.py`, `mapping.py`, `silver.py` | validação de arquivo, conversão de tipos, carga por entidade, idempotência |
| Data Quality | `data_platform/quality/rules.py`, `backend/app/data_platform/quality.py` | 40+ regras e severidades |
| Reconciliação | `reconciliation.py`, `analytics/reconciliacao_financeira.py` | verificações e gate |
| Prontidão | `backend/app/data_platform/readiness.py` | sinais e matriz de capacidades |
| Coparticipação | `backend/app/analytics/coparticipacao.py` | precedência guia × item |
| Documentação | `docs/` (modelo canônico candidato, consolidação, coparticipação, dicionário, onboarding, integração) | |

Validações executadas, todas **sem banco e sem carga**:

1. Extração automática de entidades, campos, tamanhos e mapeamentos das fontes acima. As
   tabelas de campos do layout foram **geradas** a partir delas, não digitadas.
2. Pacote de exemplo do layout (16 arquivos) passado pelo mesmo caminho do pipeline até o
   gate de qualidade (validação de arquivo → mapping v2 → derivação canônica → Data
   Quality): 0 ERROR, 0 WARNING, nenhuma linha rejeitada; situação de coparticipação de cada
   guia calculada pela regra implementada.
3. Testes automatizados que não usam banco (`tests/test_coparticipacao_layout.py`,
   `tests/test_data_platform_unit.py`) — resultado na seção 5.
4. A suíte completa **não** foi executada: ela cria bancos de teste e roda migrations, o que
   esta tarefa proíbe. Último resultado conhecido (06/11/2026, mesma árvore de trabalho): 602
   aprovados, 15 pulados, 0 falhas — **referência histórica, não reconfirmada**.

## 2. Inventário

| Item | Quantidade |
|---|---|
| Entidades canônicas de carga | 18 (7 cadastros, 3 relacionamentos/históricos, 5 financeiras, 3 assistenciais) |
| Campos canônicos documentados | 119 |
| Contratos YAML | 21 — 18 de entidade de carga + `competencia` (calendário), `tenant` (control plane), `glosa` (componente do evento) |
| Arquivos no layout v2 | 18 (9 obrigatórios no pacote, 9 opcionais) |
| Campos canônicos não transportados pelo layout v2 | 10 (AUD-03) |

## 3. Divergências

Classificação: **Bloqueante** (impede homologar ou publicar o layout para integração real) ·
**Importante** (comportamento a corrigir ou a decidir, mas contornável) · **Documental**.

### 3.1 Bloqueantes

| # | Divergência | Arquivos | Comportamento efetivo | Correção recomendada |
|---|---|---|---|---|
| AUD-01 | `beneficiario.sexo` é opcional no contrato operacional e no mapping; a coluna do banco é NOT NULL (antiga D1) | `canonical.py`, `generic_operator_v*.yaml`, `models/membership.py` | arquivo sem sexo passa no DQ e **falha na gravação** — a carga inteira é revertida | decidir: tornar obrigatório no contrato (ERROR no DQ) **ou** aceitar nulo no banco (migration) e tratar "não informado" nas análises por sexo |
| AUD-02 | `beneficiario.codigo` VARCHAR(**16**) no banco; contrato não limita tamanho (antiga D2) | `models/membership.py`, `canonical.py` | códigos/hashes maiores que 16 caracteres **falham na gravação** | ampliar a coluna (ex.: 64) e/ou validar tamanho no DQ com ERROR explícito |
| AUD-03 | O modelo canônico aceita 10 campos que o layout de arquivo v2 não transporta: no evento `especialidade_codigo`, `estabelecimento_codigo`, `prestador_solicitante_codigo`, `competencia_apresentacao`, `competencia_pagamento`, `numero_conta`, `unidade_medida`, `natureza_lancamento`; `vinculo_beneficiario.situacao`; `recebimento.competencia_recebimento` (derivada da data) | `generic_operator_v2.yaml`, `canonical.py` | integrador no layout v2 **não consegue enviar estorno de item** (valor negativo sem natureza = ERROR), nem competência de apresentação (sem completude/IBNR), nem rede (estabelecimento/solicitante) | criar o mapping da origem MV (ou `generic_operator` v3) incluindo esses campos **antes** de homologar com dados reais |
| AUD-05 | Coparticipação por guia, granularidade no item, semântica do valor pago, mapping v2 e regras de DQ correspondentes existem só na árvore de trabalho local (não commitados nem publicados) | 44 arquivos + novos (`f5a6b7c8d9e0`, `coparticipacao_guia.yaml`, `generic_operator_v2.yaml`...) | o layout v1.1 descreve funcionalidade que o ambiente de homologação ainda **não tem** | commitar, rodar CI e publicar em staging antes de entregar o layout ao integrador |

### 3.2 Importantes

| # | Divergência | Arquivos | Comportamento efetivo | Correção recomendada |
|---|---|---|---|---|
| AUD-04 | Decimal com vírgula: o conversor remove todos os pontos antes de converter | `mapping.py` (`_cast`) | `1234.56` vira **123456** sem erro (`1.234,56` funciona) | rejeitar valor com ponto seguido de 1–2 dígitos no fim (padrão de decimal com ponto) ou exigir padrão de milhar estrito; enquanto isso, regra explícita no layout §2 |
| AUD-06 | Não há exclusão lógica: cadastros e relacionamentos são UPSERT e nunca removidos por ausência | `silver.py` | plano retirado de contrato continua em `plano_contrato`; prestador/procedimento descontinuado continua no cadastro | definir política (campo `situacao`/`ativo` ou snapshot de cadastro) |
| AUD-07 | Estorno, ajuste e cancelamento de item contam como eventos (antiga pendência P4) | `aggregate.py`, `investigacao_repo.py` | frequência e custo médio incluem as linhas de estorno | decidir regra de contagem com o negócio |
| AUD-08 | Receita legada: reenviar uma competência apaga a receita legada dessa competência de **todas** as fontes do tenant; os demais fatos por competência substituem só a da mesma fonte | `silver.py` (`receitas`) | duas fontes enviando receita legada se sobrescrevem | filtrar por fonte, como nos demais fatos |
| AUD-09 | A verificação informativa "coparticipação apurada × faturada" soma itens de faturas `cancelada`/`substituida`; as demais verificações de faturamento usam só `emitida` | `reconciliacao_financeira.py` (`_coparticipacao`) | INFO com faturado superestimado quando há documento cancelado | filtrar `COALESCE(status,'emitida') = 'emitida'` |
| AUD-10 | Chave única da receita reconhecida = tenant × competência × lançamento (sem a fonte); a substituição por competência é por fonte | `models/financeiro.py`, `silver.py` | duas fontes com o mesmo id de lançamento na mesma competência colidem (erro de gravação) | incluir a fonte na chave única, como em eventos e coparticipação da guia |
| AUD-11 | Mapping v1 (em uso pelos pacotes atuais) ainda usa `default: 0` na coparticipação | `generic_operator_v1.yaml` | no v1, "não informado" vira "zero apurado" | migrar fontes para o v2; documentar a limitação do v1 |
| AUD-12 | Faixa etária fixada na 1ª competência carregada (antiga D12) | `silver.py` (`beneficiarios`) | perfil etário não evolui com o tempo | calcular a faixa por competência |
| AUD-13 | Guia divergente → vale a guia (decisão técnica conservadora, pendência P-C1) | `analytics/coparticipacao.py` | itens da guia divergente não detalham procedimento | confirmar com o negócio qual nível é a fonte da verdade |
| AUD-14 | Prontidão não tem sinal para vínculo histórico nem preço contratado | `readiness.py` | ausência não aparece na prontidão; só a investigação sinaliza | acrescentar sinais desejáveis às capacidades afetadas |
| AUD-15 | Chave do evento: YAML usa `source_system`; banco usa `source_connection_id` (antiga D7). Políticas de carga do YAML (FULL/INCREMENTAL_ID) ≠ o que a carga faz (antiga D8) | `contracts/*.yaml`, `silver.py` | documentação do YAML não descreve a carga real | alinhar os YAMLs ao comportamento implementado (layout §4 já descreve o real) |
| AUD-16 | `valor_pago` é o aprovado, não o pago em caixa; competência de pagamento não é usada (antiga P5) | `canonical.py`, `aggregate.py` | sem indicador de caixa | decidir se haverá campo de pagamento efetivo |
| AUD-17 | Ordem de carga exige que a guia tenha itens no mesmo pacote ou antes | `quality.py` | lançamento de guia antes dos itens é rejeitado | documentado no layout; avaliar se a origem garante a ordem |

### 3.3 Documentais

| # | Divergência | Arquivos | Correção recomendada |
|---|---|---|---|
| AUD-18 | Descrição de `plano.percentual_coparticipacao` no contrato operacional ainda diz "fração 0–1 aplicada sobre valor_pago" — o produto não aplica | `canonical.py` | atualizar o texto para "informativo/legado" (YAML e documentação já dizem isso) |
| AUD-19 | `MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md` mostra a "política de carga" do YAML (ex.: INCREMENTAL_ID no evento), não a efetiva | `docs/` | substituído pelo layout V1.1 para integradores; manter só como histórico |
| AUD-20 | YAMLs sem entidade de carga: `competencia` (calendário global), `tenant` (desatualizado, antiga D9), `glosa` (componente do evento); `regiao` e `diagnostico` sem YAML (antiga D10) | `data_platform/contracts/` | marcar como não-carga ou criar os contratos faltantes |
| AUD-21 | A especificação desta tarefa cita `eventos_assistenciais.csv`; o arquivo real do layout é `eventos.csv` | mapping v2 | layout documenta o nome real; não renomear sem nova versão de mapping |
| AUD-22 | "Competência fechada / em aberto" não existe como estado no pipeline (não há marca de fechamento) | `runner.py` | layout descreve o comportamento real (snapshot); avaliar marca explícita de fechamento |
| AUD-23 | Transporte (SFTP, diretório, convenção de nome de pacote) não formalizado; só upload pela API | `api/v1/routes/admin_integrations.py` | definir com o integrador MV |
| AUD-24 | Pseudonimização é responsabilidade da origem (antiga D3); metadados RAW por linha descritos no `_schema.md` × hash por arquivo implementado (antiga D11) | `contracts/_schema.md`, `mapping.py` | alinhar `_schema.md`; reforçar a regra no onboarding |
| AUD-25 | `procedimento.especialidade_codigo` nullable no YAML, obrigatório na carga (antiga D4) | `procedimento.yaml`, `canonical.py` | alinhar o YAML |

## 4. Verificações de consistência (critérios da tarefa)

| # | Verificação | Resultado |
|---|---|---|
| 1 | Entidades suportadas | 18 no contrato operacional = 18 no mapping v2 = 18 documentadas |
| 2 | Nomes de arquivos | extraídos do mapping v2 (`<entidade>.csv`) |
| 3 | Nomes e tipos de campos | gerados de `canonical.py` + tamanhos do banco; tipos do mapping |
| 4 | Obrigatoriedades | contrato operacional + mapping (padrões) + condicionais do código; divergência AUD-01 |
| 5 | Chaves de negócio | `canonical.py` (`business_key`); colisão AUD-10 |
| 6 | Relacionamentos | FKs por código do DQ (`FKS`) e `plano_fora_do_contrato` |
| 7 | Granularidades | contratos YAML + loaders |
| 8 | Competências | `canonical.py`, `aggregate.py`, `completude.py` |
| 9 | Regras financeiras | `silver.atribuicao_receita`, `aggregate.py`, `reconciliacao_financeira.py` |
| 10 | Coparticipação ITEM e GUIA | `canonical.py`, `analytics/coparticipacao.py`, testes do laboratório e do pipeline |
| 11 | Precedência e reconciliação | regra SQL + espelho Python (`classificar`) + `coparticipacao_sem_dupla_contagem` |
| 12 | Cargas e reprocessamento | loaders (`silver.py`) + idempotência por checksum (`runner.py`); AUD-06, AUD-08 |
| 13 | Compatibilidade com contratos legados | mapping v1 válido (AUD-11); receita legada aceita como fonte única |
| 14 | Prontidão | `readiness.REQUIREMENTS` reproduzida no layout §11; AUD-14 |
| 15 | Consistência dos exemplos | pacote validado até o gate: 0 ERROR / 0 WARNING |
| 16 | Nada inexistente documentado como implementado | itens não implementados marcados como pendência (exclusão lógica, tempo real, transporte, fechamento de competência, campos fora do v2) |

## 5. Resultado das validações

| Validação | Resultado |
|---|---|
| Pacote de exemplo (16 arquivos) até o gate de DQ | 0 ERROR · 0 WARNING · 0 linhas rejeitadas · guias G-1001 (sem guia), G-1002 (`guia`), G-1003 (`reconciliada`) |
| Totais esperados do exemplo (mar/2026) | apresentado − glosa 370,00 · coparticipação 76,00 · líquida 294,00 |
| `tests/test_coparticipacao_layout.py` + `tests/test_data_platform_unit.py` (sem banco) | 43 aprovados, 0 falhas |
| Suíte completa | não executada (cria bancos/migrations) — último resultado conhecido: 602 aprovados, 15 pulados, 0 falhas |

## 6. Compatibilidade com o integrador MV

O modelo canônico é independente de ERP e cobre o que o integrador MV precisa entregar:
cadastros, vínculos históricos, faturamento, receita reconhecida, contas médicas por item,
glosa e coparticipação por item e/ou guia. Para iniciar o desenvolvimento do extrator:

1. **Pode começar** pelos cadastros, vínculos, receita reconhecida e eventos, no layout v2.
2. **Antes da homologação com dados reais**: resolver AUD-01, AUD-02 e AUD-05, e criar o
   mapping próprio da origem (AUD-03) para transportar estornos de item, competência de
   apresentação, número de conta e rede.
3. Decisões de onboarding a registrar para a operadora: base da competência analítica,
   semântica do `vl_pago` (`financeiro.valor_pago`), granularidade da coparticipação e qual
   nível vale quando guia e itens divergem (AUD-13).

## 7. Status recomendado

**Publicar como "CANDIDATO — NÃO HOMOLOGADO"** para iniciar o desenvolvimento do extrator.
Não declarar homologado enquanto houver bloqueantes (AUD-01, AUD-02, AUD-03, AUD-05) e
antes de uma carga de validação com dados reais da operadora.
