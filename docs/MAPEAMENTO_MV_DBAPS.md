# Mapeamento MV Soul (schema DBAPS) → modelo canônico W2Health

> 17/12/2026 · **Fase 1: só metadados** (dicionário do Oracle: tabelas, colunas, chaves,
> comentários e estatísticas). Nenhuma linha de dado de beneficiário foi lida. Catálogos sem
> dado pessoal (`TIPO_ATENDIMENTO`, `LCTO_MENSALIDADE`) foram lidos por inteiro.
> Base: Oracle 12.1, schema `DBAPS` com 3.030 tabelas. Alvo:
> [MODELO_SEMANTICO.md](MODELO_SEMANTICO.md) §6 e o layout
> [W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md](W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md).
> Itens marcados **[F2]** só se fecham com a Fase 2 (perfil por agregados).

## 1. Visão geral

| Lado | Tabelas DBAPS | Linhas | Entidade canônica |
|---|---|---|---|
| Despesa ambulatorial | `REMESSA_PRESTADOR` (conta) + `ITREMESSA_PRESTADOR` (item) | 6,9 mi / 22,7 mi | `evento_assistencial` |
| Despesa hospitalar | `CONTA_HOSPITALAR` (conta) + `ITCONTA_HOSPITALAR` (item) | 88 mil / 8,3 mi | `evento_assistencial` |
| Lote / pagamento ao prestador | `LOTE` → `FATURA` | 382 mil / 5,3 mil | competência de pagamento (opção) |
| Receita | `MENS_USUARIO` + `ITMENS_USUARIO` (por beneficiário) | 14,5 mi / 19,8 mi | `receita_reconhecida` (contrato × plano) |
| Receita (título do contrato) | `MENS_CONTRATO` + `ITMENS_CONTRATO` | 7,5 mi / 13,0 mi | `fatura` / `fatura_item` |
| Recebimento | `MENS_CONTRATO_REC` | 7,5 mi | `recebimento` |
| Cadastros | `USUARIO`, `CONTRATO`, `EMPRESA`, `PLANO`, `PRESTADOR`, `PROCEDIMENTO`, `ESPECIALIDADE`, `GRUPO_PROCEDIMENTO` | | dimensões |

Ignorar: tabelas `LGB_*` (histórico de alteração), `*_LOG`, `DEBUG_LOG`, `GUIA_ETAPA_FRANQUIA`
e `PROCEDIMENTO_EXECUCAO_ETAPA` (logs de cálculo). `GUIA`/`ITGUIA` são **autorizações**,
não despesa: ficam fora da V1.

## 2. Cadastros

| Canônico | Origem | Campos | Observação |
|---|---|---|---|
| `plano` | `PLANO` (65) | `CD_PLANO` → codigo, `DS_PLANO` → nome | segmentação e copart informativa: [F2] em `TIP_PLANO` |
| `contrato` | `CONTRATO` (120 mil) | `CD_CONTRATO`; `TP_CONTRATO` (A = coletivo por adesão, E = empresarial, I = individual) → tipo; `CD_EMPRESA` | `CONTRATO.CD_PLANO` existe, mas plano é do beneficiário |
| `plano_contrato` | derivado | pares distintos (`USUARIO.CD_CONTRATO`, `USUARIO.CD_PLANO`) e dos itens de despesa | o DBAPS não tem tabela N:N explícita |
| `empresa` / `empresa_contrato` | `EMPRESA` (8,2 mil), `CONTRATO.CD_EMPRESA` | | só contratos empresariais têm empresa (89% dos contratos sem `CD_EMPRESA`) |
| `beneficiario` | `USUARIO` (271 mil) | `CD_MATRICULA` → **hash**; `DT_NASCIMENTO`; `TP_SEXO`; `CD_CONTRATO`; `CD_PLANO`; `NM_CIDADE`/`NM_UF`; `DT_CADASTRO` → adesão; `SN_TITULAR` | saída: ver `DESLIGAMENTO` abaixo |
| saída do beneficiário | `DESLIGAMENTO` (229 mil; PK matrícula × data) | `DT_DESLIGAMENTO`, `DT_REATIVACAO`, `CD_MOT_DESLIGAMENTO` → `MOT_DESLIG` (77 motivos, com `SN_OBITO`, `SN_INADIMPLENCIA`, `TP_DESLIGAMENTO_ANS`) | um beneficiário pode ter **vários** desligamentos e reativações. `data_saida` = último desligamento **sem** reativação; nulo se o último foi reativado |
| saída do contrato | `DESLIGA_CONTRATO` (90 mil; PK contrato × data) | `DT_DESLIGAMENTO`, `DT_REATIVACAO`, `CD_MOT_DESLIGAMENTO` | mesma regra; `DESLIGAMENTO.CD_CONTRATO`/`DT_DESLIGA_CONTRATO` liga o desligamento da vida ao do contrato |
| `vinculo_beneficiario` | `USUARIO` + `DESLIGAMENTO` + `HIS_PLANO` (79 trocas de plano) | períodos: adesão → 1º desligamento; reativação → próximo desligamento… | troca de plano é rara (79 casos); a despesa já traz `CD_CONTRATO`/`CD_PLANO` **na data de execução** |
| `prestador` | `PRESTADOR` (11 mil) | `CD_PRESTADOR`, `NM_FANTASIA`, `CD_CIDADE` → cidade/UF, `CD_TIP_PRESTADOR` → `TIP_PRESTADOR`, `TP_CREDENCIAMENTO` (P próprio · C credenciado · D cooperado · I intercâmbio · J judicial), `CD_CNES` | especialidade principal: `ESPECIALIDADE_PRESTADOR` com `SN_PRINCIPAL = 'S'` |
| `procedimento` | `PROCEDIMENTO` (352 mil) | `CD_PROCEDIMENTO` (TUSS), descrição, `CD_GRUPO_PROCEDIMENTO` → `GRUPO_PROCEDIMENTO` (263) | carregar só os procedimentos usados no período |
| `especialidade` | `ESPECIALIDADE` (116) | `CD_ESPECIALIDADE`, descrição | |

### 2.1 Granularidades de abertura (dimensões)

Cada item de despesa pode ser aberto pelas classificações abaixo. Todas são catálogos do
DBAPS, sem dado pessoal, e viram dimensões no W2Health.

| Dimensão W2Health | Origem | Valores |
|---|---|---|
| **Grupo de despesa (ANS)** | `PROCEDIMENTO.CD_ITEM_DESPESA` → `ITEM_DESPESA` → `SUBGRUPO_DESPESA` → `GRUPO_DESPESA` | 1 Consultas · 2 Exames · 3 Terapias · 4 Internação · 5 Outros atendimentos ambulatoriais · 6 Demais despesas médico-hospitalares. É a classificação contábil da ANS (RDC 85, anexos II/III), a mesma do DIOPS. Os itens ≥ 116 são lançamentos financeiros, não assistenciais |
| **Tipo de atendimento** | ambulatorial: `LOTE.CD_TIPO_ATENDIMENTO` → `TIPO_ATENDIMENTO`; hospitalar: `CONTA_HOSPITALAR.TP_CONTA_HOSPITALAR` | 1 Consultas · 2/10/11 SP/SADT · 3/12 internação · 4 honorário individual · 5 odontológico · 6 radioterapia · 7 quimioterapia · 8 OPME · 9 reembolso · 13 saúde ocupacional; hospitalar: C cirúrgico · N clínico · O obstétrico · P pediátrico · S psiquiátrico · A ambulatorial |
| **Natureza do procedimento** | `PROCEDIMENTO.TP_NATUREZA` | 1 procedimento · 2 consulta · 4 tratamento · 5 exame · 7 internação · 8 terapia · 9–12 diárias (comum, UTI, acompanhante, UTI RN) · 13–18 taxas · 19 parto · 20 SUS |
| **Tipo de grupo** | `GRUPO_PROCEDIMENTO.TP_GRU_PRO` | SP serviços profissionais · SD serviços diagnósticos · TE terapias · DI diárias · SH serviços hospitalares · MD medicamentos · MT materiais · OT órteses e próteses · ME materiais especiais · OU outros · GC grupo de coparticipação (não é classificação clínica: ignorar) |
| **Grupo de procedimento** | `PROCEDIMENTO.CD_GRUPO_PROCEDIMENTO` → `GRUPO_PROCEDIMENTO` (263, com `CD_GRUPO_PROCEDIMENTO_PAI`) | ex.: Cardiologia (diagnose), Nefrologia, Anestesiologia, tabelas TUSS 18/19/20/22 |
| **Procedimento** | `PROCEDIMENTO` (352 mil) | código, descrição, `CD_TISS`/`CD_PROCEDIMENTO_TUSS`, `TP_CODIFICACAO` (TUSS, AMB, CBHPM, Brasíndice, Simpro) |
| **Especialidade** | item → conta → `ESPECIALIDADE_PRESTADOR` principal do executante | 116 especialidades com CBO |
| **Tipo de prestador** | `PRESTADOR.CD_TIP_PRESTADOR` → `TIP_PRESTADOR` (24) | médico · hospital · laboratório · clínica · centro de diagnóstico · pronto atendimento · hospital-dia · home care · terapias · rede própria… |
| **Tipo de credenciamento** | `PRESTADOR.TP_CREDENCIAMENTO` | próprio · credenciado · cooperado · intercâmbio · judicial |
| **Tipo de contratação (plano)** | `PLANO.CD_TIP_PLANO` → `TIP_PLANO`; `PLANO.TP_NATUREZA_JURIDICA` | individual/familiar · coletivo por adesão · coletivo empresarial (com/sem patrocínio) |
| **Tipo de contrato** | `CONTRATO.TP_CONTRATO` | A adesão · E empresarial · I individual |
| **Caráter** | `TP_CARATER_SOLICITACAO` (item), `TP_CARATER_INTERNACAO` (conta hospitalar) | eletivo · urgência/emergência |
| **Faixa etária, sexo, região** | `USUARIO` | faixas ANS (RN 63) |
| **Motivo de glosa** | `CD_MOTIVO` → `MOTIVO_GLOSA` (1.674) | abre a glosa por motivo |
| **Motivo de desligamento** | `MOT_DESLIG` | abre a saída de vidas (óbito, inadimplência, pedido…) |

**Nunca extrair de `USUARIO`:** `NM_SEGURADO`, endereço, e-mail, `DS_SENHA`,
`DS_SENHA_HASH`, `CD_MATRICULA_ANS`, nomes de mãe/pai/cônjuge, documentos. A matrícula vai
como hash com sal guardado só na máquina do extrator. Sugestão: mandar `DT_NASCIMENTO`
truncada no dia 1 do mês (a faixa etária não muda).

## 3. Despesa → `evento_assistencial`

> **Achado da Fase 2 (17/12/2026), que muda a tabela abaixo:** o valor confiável da despesa
> **não está no item**, e sim na linha de pagamento da equipe:
> `ITREMESSA_PRESTADOR_EQUIPE` (ambulatorial) e `ITCONTA_MED` (hospitalar), chave
> conta × lançamento × equipe. Nelas: `VL_CONTA` = apresentado, `VL_PAGO` = pago,
> `VL_FRANQUIA` = coparticipação, `TP_SITUACAO`, `SN_PAGO`, `CD_PRESTADOR_PAGAMENTO`.
> - Ambulatorial: o item soma R$ 1,3 mi/mês; a equipe soma R$ 15–19 mi/mês.
> - Hospitalar: `ITCONTA_HOSPITALAR.VL_PAGO` **já é total** (a view `V_CONTAS_MEDICAS` do
>   MV multiplica pela quantidade de novo e chega a bilhões). Usar `ITCONTA_MED.VL_PAGO`.
> - Com a equipe, a sinistralidade preliminar fica entre 80% e 100% (2024–2026), plausível.
>
> **Status (regra de exibição × cálculo):** todo item é extraído com um status derivado.
> Só os status de cálculo entram na sinistralidade; os demais aparecem nas telas.
>
> | Status derivado | Regra no DBAPS | Entra no cálculo? |
> |---|---|---|
> | cancelado | ambulatorial: `ITREMESSA_PRESTADOR.DT_USUARIO_CANCELAMENTO` preenchida · hospitalar: **a confirmar** (ver abaixo) | não |
> | glosado | `TP_SITUACAO` GA (glosa administrativa) ou GT (glosa técnica), valor pago 0 | só como glosa |
> | em auditoria | `TP_SITUACAO` NA, ou fatura aberta (`FATURA.SN_FECHADO = 'N'`) | a decidir (provisão) |
> | auditado / liberado | `TP_SITUACAO` AA/AT e fatura fechada | sim |
>
> **Repasse** (atributo, não status de cálculo): `SN_PAGO` na equipe indica se o valor **já
> foi repassado ao prestador** (`N` = não repassado). Não filtra a sinistralidade: conta
> recente fica `N` até o repasse e já é despesa da competência (evento a liquidar). Vai
> para o evento como atributo, para abrir "repassado × a repassar". A investigar: R$ 24,6 mi
> de 2024 ainda `N` no ambulatorial (rede própria? contestação?), cruzando com
> `PRESTADOR.TP_CREDENCIAMENTO`.
>
> **Em aberto (hospitalar):** em 2024–2025 quase todo o valor hospitalar está em itens com
> `DT_USUARIO_CANCELAMENTO` preenchida **e** `SN_PAGO = 'S'` (R$ 103 mi em 2024). No nível da
> conta, o comentário dessa coluna diz "data da auditoria da conta". Ou seja, no hospitalar
> ela parece marcar auditoria, não cancelamento. Precisa de confirmação de quem opera o MV.
>
> **Competência:** `FATURA.NR_ANO/NR_MES` (competência da fatura do prestador; é como o MV
> agrega). A data do atendimento (`DT_REALIZADO`) vai como `data_evento`.

Grão: **1 linha por item**. As duas fontes viram o mesmo fato, separadas por
`source_record_id` com prefixo (`AMB:` / `HOS:`).

| Canônico | Ambulatorial (`ITREMESSA_PRESTADOR` i + `REMESSA_PRESTADOR` r) | Hospitalar (`ITCONTA_HOSPITALAR` i + `CONTA_HOSPITALAR` c) |
|---|---|---|
| `source_record_id` | `'AMB:'‖i.CD_REMESSA‖':'‖i.CD_LANCAMENTO` | `'HOS:'‖i.CD_CONTA_HOSPITALAR‖':'‖i.CD_LANCAMENTO` |
| `numero_guia` | `i.NR_GUIA` | [F2] (`c.NR_GUIA`?) |
| `beneficiario_codigo` | hash(`i.CD_USUARIO`) (7 nulos) | hash(`c.CD_USUARIO`) |
| `prestador_codigo` | `i.CD_PRESTADOR`, **senão `r.CD_PRESTADOR`** (1,27 mi itens sem prestador) | `i.CD_PRESTADOR` |
| `prestador_solicitante_codigo` | `i.CD_PRESTADOR_SOLICITANTE` | [F2] |
| `procedimento_codigo` | `i.CD_PROCEDIMENTO` | `i.CD_PROCEDIMENTO` |
| `especialidade_codigo` | `i.CD_ESPECIALIDADE`, senão `r.CD_ESPECIALIDADE` (98% nulos no item) | vazio → especialidade do procedimento |
| `data_evento` | `i.DT_REALIZADO` | `i.DT_LANCAMENTO` (ou `c.DT_INTERNACAO`) |
| `competencia` | **decisão [F2]**: mês de `DT_REALIZADO` (atendimento) ou `FATURA.NR_ANO/NR_MES` via `r.CD_LOTE` → `LOTE.CD_FATURA` (pagamento) | idem via `c.CD_LOTE` |
| `tipo_atendimento` | `LOTE.CD_TIPO_ATENDIMENTO` → de-para (1 consulta · 2/10/11 exame · 6/7 terapia · 8 opme · 5 odonto → excluir? · 9 reembolso [F2]) | `c.TP_CONTA_HOSPITALAR` (C cirurgia · N/O/P internação · A ambulatorial) |
| `quantidade` | `i.QT_PAGO` (ou `QT_COBRADO`) | `i.QT_PAGA` |
| `valor_apresentado` | `i.QT_COBRADO × i.VL_UNIT_COBRADO` | `i.VL_TOTAL_COBRADO` |
| `valor_pago` | `i.QT_PAGO × i.VL_UNIT_PAGO` | `i.VL_PAGO` |
| `valor_glosado` | apresentado − pago (motivo em `i.CD_MOTIVO` → `MOTIVO_GLOSA`) | idem |
| `valor_coparticipacao` | `i.VL_FRANQUIA` (item) | `i.VL_CO_PARTICIPACAO` (item); `c.VL_FRANQUIA` = valor da conta [F2] |
| `granularidade_coparticipacao` | `item` | `item`, ou `guia` se a copart só existir na conta [F2] |
| contrato / plano do evento | `i.CD_CONTRATO`, `i.CD_PLANO` (comentário: "na data de execução") | `i.CD_CONTRATO`, `i.CD_PLANO` |

Filtros a confirmar na Fase 2:
- **itens cancelados** (`DT_USUARIO_CANCELAMENTO` preenchido: 4,9 mi itens ambulatoriais) → excluir;
- **situação** (`TP_SITUACAO`: NA não auditada, GA glosa… 4 valores) → só contas fechadas ou todas?;
- `TP_BENEFICIARIO` (LO local · LC · LR) → intercâmbio/repasse entra na despesa?;
- `SN_FATURAR` → copart efetivamente cobrada ou só calculada;
- semântica de `valor_pago`: espera-se **antes** da copart (a copart é cobrada à parte, no
  lançamento 7 da mensalidade). Declarar `financeiro.valor_pago = antes_coparticipacao` e o
  DQ confirma.

## 4. Receita → `receita_reconhecida`

A receita vem do **item de mensalidade por beneficiário** (`ITMENS_USUARIO`), que tem
`VL_RECEITA` (receita da competência, separada de `VL_FATURAMENTO_ANTECIPADO` e
`VL_PRORATA`). Juntando com `MENS_USUARIO` (`NR_ANO`/`NR_MES`, `CD_CONTRATO`,
`CD_PLANO`, `CD_MATRICULA`) dá receita por **competência × contrato × plano**: nível
`contrato_plano`, o que libera sinistralidade contratual (nível 2 do modelo semântico).

Só entram os tipos de lançamento que são **contraprestação** (`LCTO_MENSALIDADE`;
`TP_OPERACAO` C = crédito, D = estorno):

| Entra (contraprestação) | Códigos |
|---|---|
| CPP — contraprestação pecuniária | 1 / 2001 |
| CPP — evento do sistema anterior | 10 |
| Diferenças de reajuste (retroativo, ANS, suspensão 2020) | 52, 53, 60, 86, 91, 536–542 (e os pares 20xx) |

| Fica fora | Por quê |
|---|---|
| Coparticipação (7, 55, 77, 400; 2007…) | já está do lado da despesa, abatendo a despesa líquida |
| Taxas (inscrição, carteirinha, boleto, administrativa) | não é contraprestação |
| Multa, juros, pagamento a maior | financeiro, não assistencial |
| Odontologia (80–89) e produtos avulsos (S.O.S., farmácia) | fora do escopo de saúde, se a despesa odonto também ficar fora |
| Descontos e promoções | **[F2] decidir**: desconto comercial reduz a receita reconhecida? |

A lista final de códigos vira parâmetro do extrator (não fica no código).

`MENS_CONTRATO` (título) e `MENS_CONTRATO_REC` (baixa) alimentam `fatura` / `recebimento`
(faturado × recebido, informativo).

## 5. Fase 2: perfil por agregados (próximo passo)

Consultas só com `COUNT`/`SUM`/`GROUP BY`, sem nenhuma coluna de pessoa:

1. Volume e valores por mês (atendimento × pagamento) de 2023 em diante, ambulatorial e
   hospitalar, para escolher a janela e a competência.
2. Domínios: `TP_SITUACAO`, `TP_BENEFICIARIO`, `SN_FATURAR`, `CD_TIPO_ATENDIMENTO` do
   lote, `TP_CONTA_HOSPITALAR`, com contagem e valor.
3. Efeito dos cancelados e glosas no total.
4. Receita por mês e por tipo de lançamento (`CD_LCTO_MENSALIDADE`), para confirmar a lista
   do §4.
5. Primeira sinistralidade bruta mensal (despesa ÷ receita) direto no banco: se ficar entre
   70% e 95%, o mapeamento está no caminho certo.
6. Localizar: data de desligamento efetiva, histórico de plano/contrato e especialidade
   principal do prestador.

## 6. Segurança

- O usuário disponível (`dbaps`) é **dono do schema**, com privilégios de administrador
  (`DROP ANY TABLE`, `CREATE USER`, `ALTER SYSTEM`…) e a senha parece ser a padrão de
  instalação do MV. Os scripts abrem a sessão com `SET TRANSACTION READ ONLY`, mas o
  correto é a operadora criar um usuário só de leitura.
- A credencial fica em `mv.env` na raiz (no `.gitignore`).
- Conexão: driver `oracledb` em modo thick, com o Oracle Instant Client 23
  (caminho em `ORACLE_INSTANT_CLIENT` ou `instant_client` no mv.env; a senha usa o verificador 10G, que o modo
  thin não aceita).
