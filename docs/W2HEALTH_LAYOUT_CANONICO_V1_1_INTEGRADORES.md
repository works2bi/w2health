# W2Health — Layout Canônico V1.1 para Integradores

| Controle do documento | |
|---|---|
| Versão | **1.1 — candidato** |
| Data | 06/11/2026 |
| Status de homologação | **CANDIDATO — NÃO HOMOLOGADO.** Há divergências bloqueantes abertas e o layout ainda não foi validado com dados reais de operadora ([W2HEALTH_AUDITORIA_CONTRATO_CANONICO_V1_1.md](W2HEALTH_AUDITORIA_CONTRATO_CANONICO_V1_1.md)). |
| Público | Desenvolvedores de integradores (extratores) de qualquer sistema de gestão de operadora |
| Base | Contrato operacional canônico, mapping de referência `generic_operator` v2, regras de qualidade e reconciliação implementadas e testes automatizados do W2Health V1 |
| Substitui | [MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md](MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md) como referência para integradores (aquele documento segue como histórico técnico) |
| Documentos irmãos | [Guia rápido](W2HEALTH_GUIA_RAPIDO_INTEGRACAO_V1_1.md) · [Matriz de entidades](W2HEALTH_MATRIZ_ENTIDADES_V1_1.md) · [Auditoria de consistência](W2HEALTH_AUDITORIA_CONTRATO_CANONICO_V1_1.md) |

| Versão | Data | Alteração |
|---|---|---|
| 1.0 candidato | 23/10/2026 | Consolidação cadastral e financeira (empresa, faturamento, recebimento, receita reconhecida) |
| 1.1 candidato | 06/11/2026 | Coparticipação por ITEM e por GUIA; semântica do valor aprovado; documento único para integradores |

## 1. Como usar este documento

O W2Health recebe dados da operadora em **arquivos CSV**, um arquivo por entidade, agrupados
num **pacote** de carga. Cada fonte de dados cadastrada no W2Health está ligada a um
**mapping** versionado, que traduz as colunas do arquivo para os campos do **modelo canônico**.

- O **modelo canônico** (seção 4, coluna "Campo canônico") é o contrato estável e independente
  de sistema de origem. Nenhum nome de tabela ou coluna de MV, Tasy, Benner ou outro produto
  faz parte dele.
- O **layout de arquivo de referência** é o do mapping `generic_operator` **versão 2**
  (seção 4, coluna "Coluna (layout v2)"). Um integrador pode entregar exatamente esse layout;
  ou o W2Health cria um mapping próprio para a origem, que precisa entregar os mesmos campos
  canônicos.
- Campos marcados *"não transportado no layout v2"* são aceitos pelo modelo canônico, mas o
  arquivo de referência não tem coluna para eles. Para enviá-los é preciso um mapping próprio
  (ver AUD-03 na auditoria). Para o integrador MV isso é relevante: estornos de item,
  competência de apresentação e número de conta dependem desses campos.

Ao longo do documento, **"implementado"** significa verificado no código e nos testes.
O que ainda não existe aparece como **pendência**, nunca como regra.

## 2. Formato e entrega dos arquivos

| Item | Regra implementada |
|---|---|
| Formato | CSV de texto. Arquivos binários (zip, PDF, imagem, executável) são recusados. |
| Codificação | UTF-8. BOM no início é aceito e ignorado. Outra codificação → pacote recusado. |
| Separador | `;` (ponto e vírgula). Campo com `;` deve vir entre aspas duplas (CSV padrão). |
| Cabeçalho | Obrigatório na 1ª linha, com os nomes de coluna do layout. Colunas repetidas → recusado. A ordem das colunas é livre. |
| Colunas | Todas as colunas do layout da entidade precisam existir no cabeçalho (podem vir vazias). Coluna faltando → a entidade inteira é rejeitada (`colunas_ausentes`). Colunas extras são ignoradas. |
| Nome do arquivo | `<entidade>.csv`, minúsculas, letras/dígitos/sublinhado (ex.: `eventos.csv`). Nome desconhecido para o mapping → pacote recusado. |
| Datas | `dd/mm/aaaa` (ex.: `05/03/2026`). |
| Competências | `aaaa-mm` (ex.: `2026-03`) nas colunas de competência. Internamente é sempre o 1º dia do mês. |
| Decimais | Vírgula como separador decimal, até 2 casas (ex.: `1234,56`). **Atenção: o ponto é tratado como separador de milhar e removido** — `1.234,56` vale 1234,56, mas `1234.56` vira **123456**. Nunca use ponto como decimal (AUD-04). |
| Inteiros | Sem separadores (ex.: `12`). |
| Booleanos | `S`/`N`, `sim`/`não`, `1`/`0`, `true`/`false` (sem distinção de maiúsculas). |
| Nulos | Campo vazio (ou só espaços) = ausente. Não use `NULL`, `-`, `0` ou `N/A` para "sem informação": `0` é um valor. |
| Códigos | Espaços nas pontas são removidos; códigos de cadastro são convertidos para MAIÚSCULAS. |
| Linhas em branco | Ignoradas. Linha com número de colunas diferente do cabeçalho → pacote recusado. |
| Limites (padrão da plataforma) | 50 MB por arquivo; 20 arquivos por pacote; 200 colunas; 64 KiB por linha; 5 milhões de linhas por arquivo. |
| Entrega | Upload do pacote pela API de ingestão do W2Health, por fonte cadastrada. O processamento é assíncrono (fila). Transporte por SFTP/diretório não está formalizado (pendência). |
| Idempotência | Pacote byte a byte idêntico a um já publicado pela mesma fonte não é reprocessado. |
| Versionamento | Cada fonte aponta `mapping_id` + `version`. Mudança incompatível de layout = nova versão do mapping; versões antigas continuam válidas para quem as usa. |

Dados pessoais: o código do beneficiário deve ser **pseudonimizado pela origem**. Nome, CPF,
CNS, endereço e telefone **não** fazem parte do layout e não devem ser enviados.

## 3. Modelo conceitual

```
especialidade ─┬─ procedimento ─┐
               └─ prestador ────┼─ preco_contratado (vigência)
                                │
plano ── plano_contrato (N:N) ── contrato ─┬─ empresa_contrato (papel, vigência) ── empresa
  │                                        ├─ beneficiario ── vinculo_beneficiario (vigência)
  │                                        ├─ fatura (unidade: contrato OU empresa) ── fatura_item
  │                                        │        └── recebimento
  │                                        └─ receita_reconhecida (nível de atribuição)
  └─ receita (legada: competência × plano)

evento_assistencial (ITEM) ── beneficiário, prestador, procedimento
   │                         contrato/plano = vínculo vigente na data do atendimento
   └─ numero_guia ── coparticipacao_guia (lançamento da GUIA, sem procedimento)
```

**Plano → Contrato → Beneficiário.** O plano é o produto assistencial; o contrato, o vínculo
contratual; o beneficiário, a pessoa coberta. Um contrato oferece um ou mais planos
(`plano_contrato`), e todo beneficiário (e todo período de vínculo) está num par
(contrato, plano) que existe nessa relação. A **empresa agrupa contratos** (empresariais e
coletivos por adesão) por meio de `empresa_contrato`, com papel e vigência. Ela **não** é um
nível obrigatório entre plano e contrato. Em cada data há no máximo uma empresa
**contratante** por contrato.

## 4. Entidades

A ordem de carga é resolvida pelo W2Health dentro do pacote; arquivos de referência (ex.:
beneficiários) podem vir num pacote anterior.

<!-- grupo: Cadastros -->
#### Grupo — Cadastros

### 4.1 `especialidade` — Especialidade médica/assistencial (catálogo)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `especialidade` |
| Arquivo (layout v2) | `especialidades.csv` — **obrigatório no pacote** |
| Finalidade | Especialidade médica/assistencial (catálogo). |
| Granularidade | 1 linha por especialidade |
| Obrigatoriedade para integração | Obrigatória (arquivo exigido no pacote) |
| Capacidades dependentes | todas (classificação de procedimento e prestador) |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `cod_especialidade` | texto(20) | **Obrigatório** | Código da especialidade (CBO ou tabela própria). Único por tenant. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `nome` | `nome_especialidade` | texto(80) | **Obrigatório** | Nome da especialidade. |  |
| `grupo` | `grupo` | texto(30) | Opcional | clinica · cirurgica · diagnostico · terapia (agrupador de análise). |  |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: 1 especialidade : N procedimentos; 1 : N prestadores (especialidade principal).
- Dependência de carga: nenhuma (1ª da ordem) (posição 1 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`: insere novos, atualiza existentes; o que não vem não é apagado.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- código obrigatório; repetido no arquivo = WARNING (vale a última linha).

### 4.2 `plano` — Produto assistencial comercializado pela operadora

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `plano` |
| Arquivo (layout v2) | `planos.csv` — **obrigatório no pacote** |
| Finalidade | Produto assistencial comercializado pela operadora. |
| Granularidade | 1 linha por plano |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | todas; sinistralidade por plano; receita legada |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `cod_plano` | texto(20) | **Obrigatório** | Código do produto na operadora / registro ANS. Único por tenant. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `nome` | `nome_plano` | texto(80) | **Obrigatório** | Nome comercial do plano. |  |
| `segmentacao` | `segmentacao` | texto(30) | Opcional | ambulatorial · hospitalar · completo (segmentação assistencial ANS). |  |
| `tem_coparticipacao` | `coparticipacao` | booleano | Opcional | Informativo: o produto prevê coparticipação. Não entra em cálculo. | S/N, sim/não, 1/0, true/false |
| `percentual_coparticipacao` | `perc_coparticipacao` | decimal(5,4) | Opcional (vazio = 0) | Informativo/legado. NÃO é usado para calcular coparticipação. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: Plano N:N contrato (`plano_contrato`); 1 plano : N beneficiários.
- Dependência de carga: nenhuma (posição 2 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- código obrigatório; percentual de coparticipação NÃO é exigido nem usado.

### 4.3 `contrato` — Vínculo contratual (empresarial, adesão, individual...)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `contrato` |
| Arquivo (layout v2) | `contratos.csv` — **obrigatório no pacote** |
| Finalidade | Vínculo contratual (empresarial, adesão, individual...). |
| Granularidade | 1 linha por contrato |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | Contract Intelligence; sinistralidade contratual (com receita atribuída) |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `cod_contrato` | texto(40) | **Obrigatório** | Número/identificador do contrato na operadora. Único por tenant. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `nome` | `descricao_contrato` | texto(80) | Opcional | Nome/razão social do contratante (mascarado se PF). |  |
| `tipo` | `tipo_contrato` | texto(20) | Opcional | PF · PME · Empresarial (afeta regra de reajuste — fora do escopo v1.2). |  |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: Contrato N:N plano; 1 contrato : N beneficiários; empresa agrupa contratos (opcional).
- Dependência de carga: nenhuma (posição 3 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- código obrigatório.

### 4.4 `empresa` — Pessoa jurídica que agrupa contratos (contratante, estipulante...)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `empresa` |
| Arquivo (layout v2) | `empresas.csv` — opcional |
| Finalidade | Pessoa jurídica que agrupa contratos (contratante, estipulante...). NÃO é nível obrigatório entre plano e contrato. |
| Granularidade | 1 linha por empresa |
| Obrigatoriedade para integração | Opcional |
| Capacidades dependentes | agrupamento de contratos; receita consolidada por empresa; sinistralidade da empresa |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `cod_empresa` | texto(40) | **Obrigatório** | Código da empresa na operadora. Único por tenant. NÃO é CNPJ. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `nome` | `nome_empresa` | texto(120) | **Obrigatório** | Nome/razão social de exibição (pode ser mascarado). |  |
| `tipo` | `tipo_empresa` | texto(30) | Opcional | empresarial · adesao · associacao · entidade_classe · outro. | valores: `empresarial` · `adesao` · `associacao` · `entidade_classe` · `outro` |
| `status` | `situacao` | texto(12) | Opcional | ativa · inativa. | valores: `ativa` · `inativa` |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: 1 empresa : N contratos via `empresa_contrato` (histórico).
- Dependência de carga: nenhuma (posição 5 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- sem CNPJ no layout (dado fiscal fica na origem).

### 4.5 `prestador` — Rede: prestador executante, local de atendimento ou solicitante

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `prestador` |
| Arquivo (layout v2) | `prestadores.csv` — **obrigatório no pacote** |
| Finalidade | Rede: prestador executante, local de atendimento ou solicitante. |
| Granularidade | 1 linha por prestador |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | Provider Intelligence; rede na investigação de custos |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `cod_prestador` | texto(40) | **Obrigatório** | Código do prestador na operadora (ou CNES mascarado). Único por tenant. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `nome` | `razao_social` | texto(100) | **Obrigatório** | Nome do prestador (pessoa jurídica ou física). |  |
| `tipo_prestador` | `tipo` | texto(30) | Opcional | hospital · clinica · laboratorio · pronto_atendimento · consultorio · profissional (pessoa física). Base da comparação com pares do mesmo tipo (Evolução V1). |  |
| `cidade` | `municipio` | texto(80) | **Obrigatório** | Município do prestador (deriva a região). |  |
| `uf` | `uf` | texto(2) | **Obrigatório** | UF do prestador (sigla de 2 letras; valida a região). | UF inexistente é ERROR; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `especialidade_codigo` | `cod_especialidade_principal` | texto(20) | **Obrigatório** | especialidade principal — grupo de pares da detecção de anomalia | normalizado: sem espaços nas pontas, MAIÚSCULAS |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: N prestadores : 1 especialidade principal; 1 prestador : N eventos (executante/estabelecimento/solicitante).
- Dependência de carga: especialidade (posição 7 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- UF válida (ERROR); especialidade principal existente (ERROR).

### 4.6 `procedimento` — Procedimento/item assistencial (catálogo da operadora, ex.: TUSS)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `procedimento` |
| Arquivo (layout v2) | `procedimentos.csv` — **obrigatório no pacote** |
| Finalidade | Procedimento/item assistencial (catálogo da operadora, ex.: TUSS). |
| Granularidade | 1 linha por código de procedimento |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | análises por procedimento; mix; preço contratado |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `cod_procedimento` | texto(20) | **Obrigatório** | Código do procedimento (TUSS/CBHPM ou tabela própria). Único por tenant. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `descricao` | `descricao` | texto(120) | **Obrigatório** | Descrição do procedimento. |  |
| `especialidade_codigo` | `cod_especialidade` | texto(20) | **Obrigatório** | Código de negócio do(a) especialidade — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `grupo_procedimento` | `grupo` | texto(60) | Opcional | Agrupador de análise (ex.: 'Cirurgias oftalmológicas', 'Consultas', 'Internações clínicas'). |  |
| `perfil_utilizacao` | `perfil` | texto(12) | Opcional | pontual · recorrente · variavel. APOIA (nunca prova) a hipótese de 'episódio concluído' nas coortes. | valores: `pontual` · `recorrente` · `variavel` |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: N procedimentos : 1 especialidade; 1 : N eventos.
- Dependência de carga: especialidade (posição 8 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`; grupo vazio vira "não informado".
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- especialidade existente (ERROR).

### 4.7 `beneficiario` — Pessoa coberta, no estado ATUAL do cadastro

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `beneficiario` |
| Arquivo (layout v2) | `beneficiarios.csv` — **obrigatório no pacote** |
| Finalidade | Pessoa coberta, no estado ATUAL do cadastro. |
| Granularidade | 1 linha por beneficiário |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | Beneficiary Intelligence; vidas; perfil etário; coortes |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `codigo` | `matricula` | texto(16) | **Obrigatório** | Identificador do beneficiário na operadora — pseudonimizado pela origem (nunca CPF/CNS). | Máx. 16 caracteres no banco — **ver divergência AUD-02**; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `data_nascimento` | `dt_nascimento` | data | **Obrigatório** | Usada para faixa etária e (futuro) rateio de receita por faixa. | dd/mm/aaaa |
| `sexo` | `sexo` | texto(1) | Opcional no contrato — **ver divergência AUD-01** (o banco exige) | M · F (como registrado na operadora). | valores: `M` · `F` |
| `plano_codigo` | `cod_plano` | texto(20) | **Obrigatório** | plano do beneficiário — tem de ser um dos planos do contrato | O par (contrato, plano) tem de existir em `plano_contrato`; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `contrato_codigo` | `cod_contrato` | texto(40) | **Obrigatório** | Código de negócio do(a) contrato — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `cidade` | `municipio` | texto(80) | **Obrigatório** | Município de residência (deriva a região do beneficiário). |  |
| `uf` | `uf` | texto(2) | **Obrigatório** | UF de residência (sigla de 2 letras). | UF inexistente é ERROR; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `data_adesao` | `dt_adesao` | data | **Obrigatório** | Início de vínculo. Base da coorte 'novos na carteira' e da contagem de vidas. | dd/mm/aaaa |
| `data_saida` | `dt_cancelamento` | data | Opcional | Fim de vínculo (null = ativo). Base da coorte 'saíram da carteira'. | dd/mm/aaaa; ≥ data_adesao; vazio = ativo |

**C. Chaves e relacionamentos**

- Chave de negócio: `codigo`, única por tenant.
- Relacionamentos e cardinalidade: N beneficiários : 1 par (contrato, plano) atual; histórico em `vinculo_beneficiario`.
- Dependência de carga: plano, contrato, plano_contrato (posição 9 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `codigo`. Sem histórico de vínculo, o par atual vale de `data_adesao` até `data_saida`. Faixa etária fixada na 1ª competência carregada (AUD-12).
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- saída antes da adesão (ERROR); contrato/plano inexistentes (ERROR); plano fora do contrato (ERROR); UF inválida (ERROR).

<!-- grupo: Relacionamentos e históricos -->
#### Grupo — Relacionamentos e históricos

### 4.8 `plano_contrato` — Quais planos cada contrato oferece (N:N)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `plano_contrato` |
| Arquivo (layout v2) | `plano_contratos.csv` — **obrigatório no pacote** |
| Finalidade | Quais planos cada contrato oferece (N:N). |
| Granularidade | 1 linha por par contrato × plano |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | integridade do beneficiário, vínculo, item de fatura e receita |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `contrato_codigo` | `cod_contrato` | texto(40) | **Obrigatório** | Código de negócio do(a) contrato — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `plano_codigo` | `cod_plano` | texto(20) | **Obrigatório** | Código de negócio do(a) plano — referência por código. | Um contrato pode ter vários planos (N:N); normalizado: sem espaços nas pontas, MAIÚSCULAS |

**C. Chaves e relacionamentos**

- Chave de negócio: `contrato_codigo` + `plano_codigo`, única por tenant.
- Relacionamentos e cardinalidade: N:N entre contrato e plano.
- Dependência de carga: plano, contrato (posição 4 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT pelo par; par que deixa de vir NÃO é removido.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- códigos existentes (ERROR).

### 4.9 `empresa_contrato` — Associação histórica empresa × contrato, com papel

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `empresa_contrato` |
| Arquivo (layout v2) | `empresa_contratos.csv` — opcional |
| Finalidade | Associação histórica empresa × contrato, com papel. |
| Granularidade | 1 linha por período de associação |
| Obrigatoriedade para integração | Opcional (exigida se houver empresa) |
| Capacidades dependentes | receita/sinistralidade da empresa; regra de receita sem detalhamento |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `empresa_codigo` | `cod_empresa` | texto(40) | **Obrigatório** | Código de negócio do(a) empresa — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `contrato_codigo` | `cod_contrato` | texto(40) | **Obrigatório** | Código de negócio do(a) contrato — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `papel` | `papel` | texto(20) | Opcional | vazio = contratante | valores: `contratante` · `estipulante` · `administradora` · `subestipulante`; Vazio = contratante |
| `vigencia_inicio` | `dt_inicio` | data | **Obrigatório** | Início (inclusive). | dd/mm/aaaa; Vigência [início, fim); no máximo 1 contratante por contrato em cada data |
| `vigencia_fim` | `dt_fim` | data | Opcional | exclusiva; vazio = vigente | dd/mm/aaaa |

**C. Chaves e relacionamentos**

- Chave de negócio: `contrato_codigo` + `papel` + `vigencia_inicio`, única por tenant.
- Relacionamentos e cardinalidade: N:N empresa × contrato no tempo; no máximo 1 contratante por contrato em cada data.
- Dependência de carga: empresa, contrato (posição 6 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por (contrato, papel, início).
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- vigência invertida ou sobreposta, no pacote ou com o já carregado (ERROR).

### 4.10 `vinculo_beneficiario` — Histórico de contrato/plano do beneficiário

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `vinculo_beneficiario` |
| Arquivo (layout v2) | `vinculos.csv` — opcional |
| Finalidade | Histórico de contrato/plano do beneficiário. |
| Granularidade | 1 linha por período de vínculo |
| Obrigatoriedade para integração | Opcional — recomendada |
| Capacidades dependentes | atribuição histórica da despesa a contrato/plano; vidas históricas por contrato |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `beneficiario_codigo` | `matricula` | texto(16) | **Obrigatório** | Código de negócio do(a) beneficiário — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `contrato_codigo` | `cod_contrato` | texto(40) | **Obrigatório** | Código de negócio do(a) contrato — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `plano_codigo` | `cod_plano` | texto(20) | **Obrigatório** | tem de ser um dos planos do contrato (plano_contrato) | O par (contrato, plano) tem de existir em `plano_contrato`; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `vigencia_inicio` | `dt_inicio` | data | **Obrigatório** | Início do vínculo (inclusive). | dd/mm/aaaa; Vigência [início, fim); sem sobreposição por beneficiário (no pacote e com o já carregado) |
| `vigencia_fim` | `dt_fim` | data | Opcional | exclusiva; vazio = vigente | dd/mm/aaaa |
| `situacao` | — *(não transportado no layout v2)* | texto(12) | Opcional | vazio = ativo; exposição conta só ativo (Consolidação V1) | valores: `ativo` · `suspenso` · `cancelado` |

**C. Chaves e relacionamentos**

- Chave de negócio: `beneficiario_codigo` + `vigencia_inicio`, única por tenant.
- Relacionamentos e cardinalidade: N vínculos : 1 beneficiário; cada período aponta para 1 par (contrato, plano).
- Dependência de carga: beneficiario, contrato, plano, plano_contrato (posição 10 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por (beneficiário, início). Quem tem histórico é atribuído SÓ pelo histórico; sem vínculo vigente na data → despesa não atribuída.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- vigência invertida/sobreposta (ERROR); plano fora do contrato (ERROR).

<!-- grupo: Financeiro -->
#### Grupo — Financeiro

### 4.11 `fatura` — Documento de cobrança (faturamento)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `fatura` |
| Arquivo (layout v2) | `faturas.csv` — opcional |
| Finalidade | Documento de cobrança (faturamento). |
| Granularidade | 1 linha por documento |
| Obrigatoriedade para integração | Opcional |
| Capacidades dependentes | faturado × recebido (transparência) |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `numero_documento` | `nr_documento` | texto(60) | **Obrigatório** | Número do documento na origem. Único por tenant. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `unidade_cobranca` | `unidade` | texto(12) | **Obrigatório** | contrato · empresa — quem é cobrado. Exige o código correspondente (e só ele). | valores: `contrato` · `empresa` |
| `contrato_codigo` | `cod_contrato` | texto(40) | Condicional — obrigatório se `unidade_cobranca` = contrato; vazio se = empresa | obrigatório se unidade = contrato | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `empresa_codigo` | `cod_empresa` | texto(40) | Condicional — obrigatório se `unidade_cobranca` = empresa; vazio se = contrato | obrigatório se unidade = empresa | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `competencia_faturamento` | `competencia` | competência | **Obrigatório** | Competência de FATURAMENTO (1º dia do mês). Não é a de reconhecimento nem a de recebimento. | aaaa-mm |
| `data_emissao` | `dt_emissao` | data | Opcional | Data de emissão. | dd/mm/aaaa |
| `data_vencimento` | `dt_vencimento` | data | Opcional | Vencimento. | dd/mm/aaaa |
| `valor_bruto` | `vl_bruto` | decimal(16,2) | **Obrigatório** | Valor antes de descontos e acréscimos. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR |
| `valor_desconto` | `vl_desconto` | decimal(16,2) | Opcional (vazio = 0) | Descontos (≥ 0). | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Vazio = 0 |
| `valor_acrescimo` | `vl_acrescimo` | decimal(16,2) | Opcional (vazio = 0) | Juros, multas e acréscimos (≥ 0). | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Vazio = 0 |
| `valor_total` | `vl_total` | decimal(16,2) | Opcional | se ausente: bruto − desconto + acréscimo; se informado, tem de bater | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Vazio → bruto − desconto + acréscimo; informado tem de bater (ERROR) |
| `status` | `situacao` | texto(20) | Opcional | emitida · cancelada · substituida. Só 'emitida' entra no faturado. | valores: `emitida` · `cancelada` · `substituida` |

**C. Chaves e relacionamentos**

- Chave de negócio: `numero_documento`, única por tenant.
- Relacionamentos e cardinalidade: 1 fatura : N itens : N recebimentos; unidade = contrato OU empresa.
- Dependência de carga: contrato ou empresa (posição 13 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `numero_documento`. Cancelada/substituída: reenviar com `status`; só `emitida` entra nos totais.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- unidade sem (ou com os dois) códigos (ERROR); total ≠ bruto − desconto + acréscimo (ERROR).

### 4.12 `fatura_item` — Itens do documento (mensalidade, coparticipação faturada, taxa...)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `fatura_item` |
| Arquivo (layout v2) | `fatura_itens.csv` — opcional |
| Finalidade | Itens do documento (mensalidade, coparticipação faturada, taxa...). |
| Granularidade | 1 linha por item do documento |
| Obrigatoriedade para integração | Opcional |
| Capacidades dependentes | composição do faturado; coparticipação FATURADA |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `numero_documento` | `nr_documento` | texto(60) | **Obrigatório** | Código de negócio do(a) fatura (documento) — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `numero_item` | `nr_item` | texto(40) | **Obrigatório** | Número do item no documento. |  |
| `natureza` | `natureza` | texto(20) | Opcional | vazio = mensalidade | valores: `mensalidade` · `coparticipacao` · `taxa` · `ajuste` · `retroativo` · `desconto` · `acrescimo` · `outro`; Vazio = mensalidade |
| `contrato_codigo` | `cod_contrato` | texto(40) | Opcional | Código de negócio do(a) contrato — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `plano_codigo` | `cod_plano` | texto(20) | Opcional | Código de negócio do(a) plano — referência por código. | Com contrato: o plano tem de ser do contrato; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `competencia_referencia` | `competencia_ref` | competência | Opcional | Competência de cobertura do item. | aaaa-mm |
| `quantidade_beneficiarios` | `qtd_vidas` | inteiro | Opcional | Vidas cobradas no item. |  |
| `valor` | `vl_item` | decimal(16,2) | **Obrigatório** | Valor do item. Negativo só em desconto/ajuste/retroativo. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Negativo só em desconto/ajuste/retroativo |

**C. Chaves e relacionamentos**

- Chave de negócio: `numero_documento` + `numero_item`, única por tenant.
- Relacionamentos e cardinalidade: N itens : 1 fatura; opcional contrato × plano.
- Dependência de carga: fatura (posição 14 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: SUBSTITUIÇÃO por documento: os itens de cada documento enviado substituem os itens anteriores dele.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- negativo fora de desconto/ajuste/retroativo (ERROR); plano fora do contrato (ERROR); Σ itens × total (reconciliação).

### 4.13 `recebimento` — Baixa (crédito recebido) de um documento

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `recebimento` |
| Arquivo (layout v2) | `recebimentos.csv` — opcional |
| Finalidade | Baixa (crédito recebido) de um documento. |
| Granularidade | 1 linha por baixa |
| Obrigatoriedade para integração | Opcional |
| Capacidades dependentes | faturado × recebido |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `numero_recebimento` | `nr_baixa` | texto(60) | **Obrigatório** | Identificador da baixa na origem. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `numero_documento` | `nr_documento` | texto(60) | Opcional | Código de negócio do(a) fatura (documento) — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `data_recebimento` | `dt_pagamento` | data | **Obrigatório** | Data do crédito. | dd/mm/aaaa |
| `competencia_recebimento` | — *(não transportado no layout v2)* | competência | Opcional | se ausente: mês de data_recebimento | Vazio → mês de data_recebimento |
| `valor_recebido` | `vl_pago` | decimal(16,2) | **Obrigatório** | Valor recebido (≥ 0). | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; ≥ 0 |

**C. Chaves e relacionamentos**

- Chave de negócio: `numero_recebimento`, única por tenant.
- Relacionamentos e cardinalidade: N recebimentos : 1 fatura (quando identificada).
- Dependência de carga: fatura (se informada) (posição 15 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por `numero_recebimento`.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- valor negativo (ERROR).

### 4.14 `receita_reconhecida` — Receita RECONHECIDA, no nível de atribuição que a origem permite

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `receita_reconhecida` |
| Arquivo (layout v2) | `receitas_reconhecidas.csv` — opcional |
| Finalidade | Receita RECONHECIDA, no nível de atribuição que a origem permite. |
| Granularidade | 1 linha por lançamento reconhecido |
| Obrigatoriedade para integração | Condicional — esta OU `receita` para sinistralidade; exigida para sinistralidade de contrato/empresa |
| Capacidades dependentes | sinistralidade da operadora; sinistralidade contratual e da empresa |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `source_record_id` | `id_lancamento` | texto(120) | **Obrigatório** | Identificador do lançamento na origem (chave com a competência). |  |
| `competencia` | `competencia` | competência | **Obrigatório** | competência de RECONHECIMENTO | aaaa-mm |
| `contrato_codigo` | `cod_contrato` | texto(40) | Condicional — informe contrato (detalhado) OU empresa (consolidado), nunca os dois | Código de negócio do(a) contrato — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `plano_codigo` | `cod_plano` | texto(20) | Opcional | Código de negócio do(a) plano — referência por código. | Com contrato: o plano tem de ser do contrato; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `empresa_codigo` | `cod_empresa` | texto(40) | Condicional — só para cobrança consolidada SEM detalhamento por contrato | cobrança consolidada da empresa SEM detalhamento por contrato | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `natureza` | `natureza` | texto(20) | Opcional | vazio = contraprestacao | valores: `contraprestacao` · `ajuste` · `outro`; Vazio = contraprestacao |
| `numero_documento` | `nr_documento` | texto(60) | Opcional | Documento de cobrança de origem. O mesmo documento não pode ter receita consolidada E detalhada. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `quantidade_beneficiarios` | `qtd_vidas` | inteiro | Opcional | Vidas da contraprestação. |  |
| `receita_contraprestacao` | `vl_reconhecido` | decimal(16,2) | **Obrigatório** | Valor reconhecido. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Negativo só em natureza `ajuste` |

**C. Chaves e relacionamentos**

- Chave de negócio: `competencia` + `source_record_id`, única por tenant × fonte.
- Relacionamentos e cardinalidade: N lançamentos : 1 contrato (× plano) OU 1 empresa OU nenhum (não atribuída).
- Dependência de carga: contrato, plano, empresa (quando informados) (posição 16 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: SNAPSHOT por competência e fonte: a competência reenviada substitui a anterior da mesma fonte.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- contrato E empresa juntos (ERROR); documento consolidado E detalhado (ERROR); código sem cadastro → preservada como não atribuída (WARNING).

### 4.15 `receita` — Receita consolidada LEGADA: contraprestação por competência × plano

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `receita` |
| Arquivo (layout v2) | `receitas.csv` — opcional |
| Finalidade | Receita consolidada LEGADA: contraprestação por competência × plano. |
| Granularidade | competência × plano |
| Obrigatoriedade para integração | Condicional — esta OU `receita_reconhecida` para sinistralidade |
| Capacidades dependentes | sinistralidade da operadora e por plano (fonte legada) |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `competencia` | `competencia` | competência | **Obrigatório** | Mês de competência da receita (1º dia). | aaaa-mm |
| `plano_codigo` | `cod_plano` | texto(20) | **Obrigatório** | Código de negócio do(a) plano — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `quantidade_beneficiarios` | `qtd_vidas` | inteiro | **Obrigatório** | Vidas expostas no mês (base do PMPM / exposição). |  |
| `receita_contraprestacao` | `valor_contraprestacao` | decimal(16,2) | **Obrigatório** | Contraprestação (prêmio) reconhecida no mês para o plano. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; ≥ 0 |

**C. Chaves e relacionamentos**

- Chave de negócio: `competencia` + `plano_codigo`, única por tenant.
- Relacionamentos e cardinalidade: N receitas : 1 plano.
- Dependência de carga: plano (posição 12 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: SNAPSHOT por competência: as competências enviadas substituem TODA a receita legada dessas competências no tenant.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- valor negativo (ERROR); par repetido (WARNING).

<!-- grupo: Assistencial -->
#### Grupo — Assistencial

### 4.16 `evento_assistencial` — Item de conta médica: atendimento/procedimento de um beneficiário

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `evento_assistencial` |
| Arquivo (layout v2) | `eventos.csv` — **obrigatório no pacote** |
| Finalidade | Item de conta médica: atendimento/procedimento de um beneficiário. Base de toda a despesa. |
| Granularidade | 1 linha por ITEM de conta |
| Obrigatoriedade para integração | Obrigatória |
| Capacidades dependentes | todas as análises de despesa |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `source_record_id` | `id_item` | texto(120) | **Obrigatório** | Identificador ESTÁVEL do item na origem (um por item de conta). |  |
| `beneficiario_codigo` | `matricula` | texto(16) | **Obrigatório** | Código de negócio do(a) beneficiário — referência por código. | Tem de existir (no pacote ou já carregado); normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `prestador_codigo` | `cod_prestador` | texto(40) | **Obrigatório** | Código de negócio do(a) prestador — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `procedimento_codigo` | `cod_procedimento` | texto(20) | **Obrigatório** | Código de negócio do(a) procedimento — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `especialidade_codigo` | — *(não transportado no layout v2)* | texto(20) | Opcional | Código de negócio do(a) especialidade — referência por código. |  |
| `estabelecimento_codigo` | — *(não transportado no layout v2)* | texto(40) | Opcional | local do atendimento (prestador) — opcional; executante = prestador_codigo |  |
| `prestador_solicitante_codigo` | — *(não transportado no layout v2)* | texto(40) | Opcional | quem solicitou (prestador) — opcional |  |
| `data_evento` | `dt_atendimento` | data | **Obrigatório** | Data do atendimento. | dd/mm/aaaa; Data do atendimento; decide o contrato/plano pelo vínculo vigente |
| `competencia` | `dt_atendimento` (mês) | competência | Opcional | Competência ANALÍTICA da despesa. No layout v2 = mês de `dt_atendimento` (decisão de onboarding). | dd/mm/aaaa → mês |
| `competencia_apresentacao` | — *(não transportado no layout v2)* | competência | Opcional | Competência em que a conta foi APRESENTADA pelo prestador (Consolidação V1). |  |
| `competencia_pagamento` | — *(não transportado no layout v2)* | competência | Opcional | Competência de PAGAMENTO/contabilização (Consolidação V1). A competência analítica é `competencia` (decisão de onboarding no mapping). |  |
| `numero_guia` | `nr_guia` | texto(60) | Condicional — obrigatório quando houver coparticipação por guia | Guia de origem (código NÃO global: vale dentro de tenant × fonte). Liga o item à coparticipação apurada no nível da guia (coparticipacao_guia). Guia autorizada NÃO é conta apresentada nem paga. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `numero_conta` | — *(não transportado no layout v2)* | texto(60) | Opcional | Conta médica (cabeçalho) à qual o item pertence. O grão do evento é o ITEM. |  |
| `unidade_medida` | — *(não transportado no layout v2)* | texto(20) | Opcional | Unidade de `quantidade` (sessão, diária, unidade, ml...). |  |
| `natureza_lancamento` | — *(não transportado no layout v2)* | texto(14) | Opcional | vazio = normal; estorno/ajuste/cancelamento admitem valor negativo | valores: `normal` · `estorno` · `ajuste` · `cancelamento`; Vazio = normal |
| `tipo_atendimento` | `tipo_guia` | texto(20) | **Obrigatório** | consulta · exame · terapia · pronto_socorro · internacao · cirurgia · opme. | valores: `consulta` · `exame` · `terapia` · `pronto_socorro` · `internacao` · `cirurgia` · `opme`; No layout v2 vem como código em `tipo_guia`: 1 consulta · 2 exame · 3 internação · 4 pronto-socorro · 5 terapia · 6 cirurgia · 7 OPME |
| `quantidade` | `qtd` | inteiro | Opcional (vazio = 1) | Quantidade do item (sessões, diárias...). | Vazio = 1 |
| `valor_apresentado` | `vl_apresentado` | decimal(14,2) | **Obrigatório** | Despesa BRUTA apresentada pelo prestador. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Negativo só com `natureza_lancamento` estorno/ajuste/cancelamento |
| `valor_glosado` | `vl_glosa` | decimal(14,2) | Opcional (vazio = 0) | Parcela glosada (não paga ao prestador). | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Vazio = 0; glosa > apresentado é ERROR |
| `valor_pago` | `vl_pago` | decimal(14,2) | Opcional | Valor APROVADO (apresentado − glosado), antes da coparticipação. Não é valor pago em caixa. | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Vazio → apresentado − glosado. Semântica da origem declarada no mapping (`financeiro.valor_pago`); se a origem envia o aprovado líquido de coparticipação, a carga soma de volta a coparticipação do item |
| `valor_coparticipacao` | `vl_coparticipacao` | decimal(14,2) | Opcional | coparticipação JÁ APURADA pela origem para o item (inclusive 0); ausente = não informada no item (vale 0 e não detalha a guia) | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Valor JÁ APURADO pela origem (o W2Health não calcula). Vazio = não informado no item (vale 0) |
| `granularidade_coparticipacao` | `granularidade_copart` | texto(5) | Condicional — `guia` quando o valor está só na guia | item · guia (o valor está só na guia — o item vem vazio/0). Vazio: item quando valor_coparticipacao veio, senão não informado | valores: `item` · `guia`; `guia` exige valor vazio/0 no item. Vazio → `item` se o valor veio |

**C. Chaves e relacionamentos**

- Chave de negócio: `source_record_id`, única por tenant × fonte.
- Relacionamentos e cardinalidade: N itens : 1 beneficiário, 1 prestador, 1 procedimento; N itens : 1 guia (`numero_guia`).
- Dependência de carga: beneficiario, prestador, procedimento (e vínculos, se houver) (posição 17 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: SNAPSHOT por competência e fonte: a competência reenviada substitui todos os itens dela daquela fonte. Contrato/plano congelados pelo vínculo vigente na data do atendimento.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- FKs inexistentes, data ausente, valores negativos fora de estorno, glosa > apresentado, granularidade incoerente e semântica do valor pago divergente (ERROR); coparticipação > aprovado (WARNING).

### 4.17 `coparticipacao_guia` — Coparticipação JÁ APURADA pela origem no nível da GUIA (sem procedimento)

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `coparticipacao_guia` |
| Arquivo (layout v2) | `coparticipacoes_guia.csv` — opcional |
| Finalidade | Coparticipação JÁ APURADA pela origem no nível da GUIA (sem procedimento). |
| Granularidade | 1 linha por lançamento de coparticipação da guia |
| Obrigatoriedade para integração | Opcional — só quando a origem apura por guia |
| Capacidades dependentes | coparticipação consolidada quando não há detalhe por item |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `source_record_id` | `id_lancamento` | texto(120) | **Obrigatório** | identificador do LANÇAMENTO de coparticipação na origem (ajuste e estorno têm o seu) | Ajuste e estorno = NOVO identificador; nunca sobrescreve o lançamento original |
| `numero_guia` | `nr_guia` | texto(60) | **Obrigatório** | guia dos itens (evento_assistencial.numero_guia, mesma fonte) | Precisa de ao menos um item (evento) da MESMA fonte, no pacote ou já carregado; normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `competencia` | `competencia` | competência | **Obrigatório** | competência de referência do fato | aaaa-mm |
| `valor_coparticipacao` | `vl_coparticipacao` | decimal(14,2) | **Obrigatório** | coparticipação apurada pela origem para a guia | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; Negativo só em estorno/ajuste/cancelamento |
| `natureza_lancamento` | `natureza` | texto(14) | Opcional | vazio = normal; estorno/ajuste/cancelamento admitem negativo | valores: `normal` · `estorno` · `ajuste` · `cancelamento` |

**C. Chaves e relacionamentos**

- Chave de negócio: `source_record_id`, única por tenant × fonte.
- Relacionamentos e cardinalidade: N lançamentos : 1 guia; 1 guia : N itens (mesma fonte).
- Dependência de carga: evento_assistencial (os itens da guia) (posição 18 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: SNAPSHOT por competência e fonte; lançamento reenviado em outra competência substitui o seu registro.
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- guia sem itens (ERROR); negativo fora de estorno/ajuste (ERROR); competência ≠ dos itens (WARNING); divergência guia × itens (WARNING); parcial (INFO).

### 4.18 `preco_contratado` — Tabela de preço negociada prestador × procedimento

**A. Identificação**

| | |
|---|---|
| Entidade canônica | `preco_contratado` |
| Arquivo (layout v2) | `precos.csv` — opcional |
| Finalidade | Tabela de preço negociada prestador × procedimento. |
| Granularidade | 1 linha por vigência de preço |
| Obrigatoriedade para integração | Opcional |
| Capacidades dependentes | efeito "preço contratual" (reajuste com evidência) na investigação de custos |

**B. Campos**

| Campo canônico | Coluna (layout v2) | Tipo | Obrigatório | Descrição | Regra / observação |
|---|---|---|---|---|---|
| `prestador_codigo` | `cod_prestador` | texto(40) | **Obrigatório** | Código de negócio do(a) prestador — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `procedimento_codigo` | `cod_procedimento` | texto(20) | **Obrigatório** | Código de negócio do(a) procedimento — referência por código. | normalizado: sem espaços nas pontas, MAIÚSCULAS |
| `vigencia_inicio` | `dt_inicio_vigencia` | data | **Obrigatório** | Início da vigência (inclusive). Uma nova vigência = um reajuste/renegociação. | dd/mm/aaaa; Vigência [início, fim); sem sobreposição por prestador × procedimento |
| `vigencia_fim` | `dt_fim_vigencia` | data | Opcional | exclusiva; vazio = vigente | dd/mm/aaaa |
| `valor_unitario` | `vl_unitario` | decimal(14,2) | **Obrigatório** | valor por unidade (quantidade) do item | vírgula decimal (ex.: 1234,56); ponto é lido como MILHAR; > 0 |
| `tipo_remuneracao` | `tipo_remuneracao` | texto(20) | Opcional | tabela · pacote · diaria · honorario · outro — informativo, não entra no cálculo. | valores: `tabela` · `pacote` · `diaria` · `honorario` · `outro` |

**C. Chaves e relacionamentos**

- Chave de negócio: `prestador_codigo` + `procedimento_codigo` + `vigencia_inicio`, única por tenant.
- Relacionamentos e cardinalidade: N preços : 1 prestador × 1 procedimento.
- Dependência de carga: prestador, procedimento (posição 11 de 18 na ordem de carga).

**D. Regras de integração**

- Carga: UPSERT por (prestador, procedimento, início).
- Idempotência: reenviar um pacote byte a byte idêntico pela mesma fonte não reprocessa nada.

**E. Qualidade**

- valor ≤ 0, vigência invertida/sobreposta (ERROR).

## 5. Regras cadastrais oficiais

1. **Códigos de negócio**: as referências entre arquivos são feitas por código (ex.:
   `cod_plano`), nunca por identificador interno. Um código referenciado precisa existir no
   mesmo pacote ou já ter sido carregado antes pelo tenant; senão, a linha é rejeitada
   (`fk_inexistente_<campo>`).
2. **Plano × contrato**: o par (contrato, plano) do beneficiário, do vínculo, do item de
   fatura e da receita reconhecida tem de existir em `plano_contrato`
   (`plano_fora_do_contrato`, ERROR).
3. **Vigências** (vínculo, preço contratado, empresa × contrato): intervalo `[início, fim)`,
   fim exclusivo, vazio = vigente. Sobreposição para a mesma chave é ERROR, dentro do pacote
   **e** contra o que já foi carregado. Reenviar a mesma vigência (mesmo início) é atualização.
4. **Atribuição histórica da despesa**: o contrato e o plano de cada item são os do vínculo
   vigente **na data do atendimento**, gravados no momento da carga. Quem tem histórico de
   vínculo é atribuído só por ele; quem não tem usa o cadastro atual, e só se
   `data_adesao ≤ data < data_saida`. Sem vínculo vigente, a despesa fica **não atribuída**
   (aparece como "Não atribuído" nos recortes por contrato/plano). O cadastro atual nunca
   reclassifica despesa de competências passadas.
5. **Vidas por contrato**: contadas pelo vínculo vigente no **1º dia** da competência (com
   histórico, só situação vazia/`ativo`).
6. **Beneficiário** guarda o estado atual. Saída da carteira = `data_saida` preenchida.

## 6. Regras financeiras oficiais

Cada fato financeiro tem a sua entidade, o seu grão e a sua competência. **Faturado,
reconhecido e recebido não são sinônimos e nunca são somados entre si.**

| Fato | Entidade | Grão | Competência | Entra na sinistralidade? |
|---|---|---|---|---|
| Faturamento | `fatura` / `fatura_item` | documento / item | faturamento | não |
| Recebimento | `recebimento` | baixa | recebimento | não |
| Receita reconhecida | `receita_reconhecida` | lançamento, com nível de atribuição | reconhecimento | **sim** |
| Receita legada | `receita` | competência × plano | reconhecimento | sim, se não houver reconhecida |
| Despesa assistencial | `evento_assistencial` | item de conta | analítica (atendimento, no layout v2) | **sim** |
| Glosa | campo do item | item | do item | reduz a despesa |
| Coparticipação | item e/ou `coparticipacao_guia` | item / lançamento da guia | do item / do lançamento | reduz a despesa |

### 6.1 Faturamento

- `unidade_cobranca = contrato`: documento por contrato (`contrato_codigo` obrigatório).
- `unidade_cobranca = empresa`: documento consolidado da empresa (`empresa_codigo`
  obrigatório). Pode ou não ter itens detalhados por contrato × plano.
- Só documentos com `status` vazio ou `emitida` entram nos totais de faturado; `cancelada` e
  `substituida` ficam registrados, mas fora dos totais.
- Descontos e acréscimos ficam no documento e nos itens de natureza `desconto`/`acrescimo`
  — não são receita reconhecida.

### 6.2 Receita reconhecida e legada

Nível de atribuição, decidido pelo W2Health a partir do que a origem informou **e** do que
existe no cadastro (nunca inferido, nunca rateado):

| A origem informou | Existe no cadastro | Nível |
|---|---|---|
| contrato + plano | ambos | `contrato_plano` |
| contrato | sim | `contrato` |
| só empresa (cobrança consolidada **sem** detalhamento) | sim | `empresa` |
| algum código sem cadastro | não | `nao_atribuida` — preservada (WARNING), nunca descartada |

- **Rateio é proibido**: nenhuma receita é distribuída por vidas, despesa ou outra regra.
  Receita de empresa sem detalhamento continua no nível da empresa.
- O mesmo `numero_documento` não pode ter linhas consolidadas (empresa) **e** detalhadas
  (contrato): ERROR na carga.
- **Receita da operadora**, por competência: **uma** fonte — a reconhecida (todos os níveis)
  se houver; senão a legada por plano. Nunca as duas somadas. Se as duas existirem e
  diferirem mais de R$ 0,01, a competência fica **divergente**: a sinistralidade dela não é
  publicada e a carga que causou a divergência é reprovada.
- Receita nunca é cruzada com beneficiários, contratos ou eventos de forma que se repita:
  ela é agregada no seu próprio grão antes de qualquer comparação com a despesa.

### 6.3 Recebimento

Baixa de um documento (`numero_documento` opcional). Serve para faturado × recebido
(informativo). Recebido não é receita reconhecida.

### 6.4 Despesa, glosa, coparticipação e despesa líquida

```
valor_apresentado   despesa BRUTA apresentada pelo prestador
valor_glosado       parcela glosada pela operadora
valor_pago          APROVADO = apresentado − glosado, ANTES da coparticipação (não é caixa)
coparticipação      JÁ APURADA pela origem — item e/ou guia (seção 7)
despesa líquida     = apresentado − glosado − coparticipação
```

A despesa líquida é a base oficial da sinistralidade; a bruta é sempre exibida ao lado.

### 6.5 Sinistralidade

- **Da operadora**: despesa líquida da competência ÷ receita da competência (fonte única)
  × 100. Não publicada se a receita da competência estiver divergente.
- **Do contrato**: despesa líquida atribuída ao contrato ÷ receita reconhecida **atribuída**
  ao contrato × 100. Publicada **somente** se houver receita atribuída (> 0), a competência
  não estiver divergente e a empresa contratante do contrato **não** tiver receita
  consolidada sem detalhamento na competência (ela pode conter parte da receita desse
  contrato). Caso contrário, o produto mostra o motivo: `sem_receita_atribuida`,
  `receita_divergente` ou `receita_empresa_sem_detalhamento`.
- **Da empresa**: despesa dos contratos em que ela é contratante ÷ (receita atribuída a esses
  contratos + receita consolidada da empresa).

## 7. Coparticipação — definição consolidada

### 7.1 Conceito

O W2Health **não calcula** a coparticipação contratual. Ele recebe os valores **já apurados**
pelo sistema de gestão da operadora. O layout **não exige** percentual de coparticipação por
plano, valor por grupo de eventos, regra contratual de cálculo ou exceção por beneficiário.
Os campos `tem_coparticipacao` e `percentual_coparticipacao` do plano são opcionais e só
informativos: não entram em nenhum cálculo.

### 7.2 Por ITEM (preferencial)

`valor_coparticipacao` no item (`eventos.csv`, coluna `vl_coparticipacao`), com
`granularidade_coparticipacao` = `item` (ou vazia, quando o valor vem). Zero informado é
"apurado zero"; vazio é "não informado" (vale 0, não é erro). Permite análises por
procedimento e prestador.

### 7.3 Por GUIA (alternativa)

Arquivo opcional `coparticipacoes_guia.csv`: um **lançamento** por linha, com `nr_guia`,
competência e valor. Os itens da guia devem vir com `granularidade_copart = guia` e
coparticipação vazia (ou 0). O valor da guia **nunca** é distribuído entre os itens.

A guia é identificada por tenant × fonte × `numero_guia`. O código **não é global**: o
mesmo número em outra fonte ou em outro tenant é outra guia. Toda guia com lançamento precisa
ter ao menos um item da mesma fonte, carregado no mesmo pacote ou antes.

### 7.4 Precedência (regra implementada)

"Item informado" = granularidade `item`, ou granularidade vazia com valor diferente de zero.

| Situação da guia | Quando | Vale no consolidado | Detalhe por procedimento | Fica "sem procedimento" |
|---|---|---|---|---|
| sem lançamento de guia | só itens | Σ itens | itens | 0 |
| detalhamento completo (`reconciliada`) | todos os itens informados e Σ itens = guia (± R$ 0,01) | Σ itens | itens | 0 |
| detalhamento parcial (`parcial`) | parte dos itens informada; Σ informados entre 0 e a guia | guia | itens informados | guia − Σ informados |
| somente guia (`guia`) | nenhum item informado | guia | nada | guia |
| divergência (`divergente`) | todos informados e Σ ≠ guia, ou parcial acima da guia | guia | nada (itens desconsiderados no detalhe) | guia |

- Cabeçalho e itens **nunca** são somados como fatos independentes.
- A parte "sem procedimento" entra no total da operadora, na sinistralidade, no contrato, no
  plano, no beneficiário, na faixa etária e na região — nesses recortes, só quando o valor é
  único entre os itens da guia. Ela **não** entra em procedimento, grupo, especialidade, tipo
  de atendimento nem prestador.
- **Ajustes e estornos**: lançamento próprio, com `id_lancamento` novo e `natureza`
  `estorno`/`ajuste`/`cancelamento` (pode ser negativo). O valor da guia é a soma dos seus
  lançamentos. O lançamento fica na competência informada nele, mesmo que difira da dos
  itens (WARNING).
- **Reprocessamento**: reenviar uma competência substitui os lançamentos de guia dessa
  competência e fonte. Um lançamento reenviado em outra competência substitui o seu
  registro (mesmo `id_lancamento`). Nada se acumula.

### 7.5 Semântica financeira

- **Apurada** (itens e guias) ≠ **faturada** ao beneficiário (`fatura_item` de natureza
  `coparticipacao`) ≠ **recebida** (`recebimento`). Nada presume que o apurado foi faturado
  ou recebido. A comparação apurado × faturado é só informativa.
- **Sem desconto duplo**: a despesa líquida é apresentado − glosado − coparticipação e nunca
  usa `valor_pago`. O que o `vl_pago` da origem representa é declarado por fonte
  (`financeiro.valor_pago` do mapping):
  - `antes_coparticipacao` (padrão): o aprovado vem antes da coparticipação e é usado como
    veio;
  - `liquido_coparticipacao`: a origem já descontou a coparticipação; o W2Health soma de
    volta a coparticipação do item para guardar o aprovado (se a coparticipação só existe na
    guia, o aprovado passa a ser apresentado − glosado).
  - Se os dados se comportarem como a **outra** semântica (nos itens com coparticipação,
    `vl_pago` = apresentado − glosado − coparticipação, ou o inverso), a carga é
    **bloqueada** (`semantica_valor_pago_divergente`).

### 7.6 Arquivos

| Arquivo | Obrigatório? | Colunas de coparticipação |
|---|---|---|
| `eventos.csv` | **sim** | `vl_coparticipacao`, `granularidade_copart`, `nr_guia` (as três colunas precisam existir no cabeçalho; podem vir vazias) |
| `coparticipacoes_guia.csv` | não — só se a origem apura por guia | `id_lancamento`, `nr_guia`, `competencia`, `vl_coparticipacao`, `natureza` |

## 8. Competências e periodicidade

| Competência | Onde | Usada em cálculo atual? |
|---|---|---|
| Atendimento | `data_evento` → `competencia` | **Sim**: é a competência analítica da despesa no layout v2 (decisão de onboarding registrada no mapping) |
| Apresentação | `competencia_apresentacao` (não transportada no v2) | Sim, quando existe: completude da competência e estimativa de contas a chegar (IBNR) |
| Pagamento | `competencia_pagamento` (não transportada no v2) | Não (preservada) |
| Faturamento | `fatura.competencia_faturamento` | Faturado × recebido (informativo) |
| Reconhecimento | `receita_reconhecida.competencia`, `receita.competencia` | **Sim**: receita da sinistralidade |
| Recebimento | `recebimento.competencia_recebimento` (derivada da data no v2) | Faturado × recebido (informativo) |
| Referência da guia | `coparticipacao_guia.competencia` | Sim: coparticipação da guia |

Não há equivalência automática entre competências: o W2Health não converte uma na outra.

**Modalidades de carga**

- **Competência fechada** (recomendada para a primeira homologação): enviar a competência
  completa e já conciliada na origem. É a forma em que a reconciliação tem significado pleno.
- **Competência em aberto**: o pipeline aceita reenviar a mesma competência quantas vezes for
  preciso — cada envio **substitui** a anterior para os fatos por competência (eventos,
  receita reconhecida, receita legada, coparticipação da guia). Indicadores dessa competência
  mudam a cada reenvio. Com a competência de apresentação disponível, o produto estima a
  completude da competência; sem ela, não há essa estimativa.
- Não há suporte a carga em tempo real nem a streaming: a carga é por pacote de arquivos,
  processada de forma assíncrona.

## 9. Cargas iniciais, incrementais e reprocessamento

| Situação | Como enviar | Comportamento implementado |
|---|---|---|
| Carga inicial | Pacote com todos os cadastros obrigatórios + eventos (+ receita) das competências do histórico | Cadastros por UPSERT; fatos por competência |
| Incremental — cadastros | Só as linhas novas ou alteradas | UPSERT pela chave de negócio; nada é apagado |
| Incremental — fatos por competência | A competência **inteira** (não só as linhas novas) | A competência enviada substitui a anterior da mesma fonte; competências não enviadas ficam como estavam |
| Atualização de um item | Reenviar a competência com o item alterado | Substituição da competência |
| Glosa tardia, reversão de glosa | Reenviar a competência do item | Idem |
| Estorno / ajuste de item | Linha própria com `natureza_lancamento` e valor negativo | Aceito pelo modelo canônico, mas **não transportado no layout v2** (AUD-03); estornos contam como eventos (AUD-07) |
| Estorno / ajuste de coparticipação da guia | Lançamento próprio em `coparticipacoes_guia.csv` | Seção 7.4 |
| Cancelamento de fatura | Reenviar o documento com `status` = `cancelada`/`substituida` | Sai dos totais de faturado |
| Exclusão de cadastro | — | **Não suportado**: cadastros não são apagados por ausência. Beneficiário que sai = `dt_cancelamento` (AUD-06) |
| Itens de fatura | Todos os itens do documento | Os itens do documento enviado substituem os anteriores dele |
| Reprocessamento idêntico | — | Pacote idêntico já publicado não é reprocessado |

**Atenção — receita legada (`receitas.csv`)**: o envio de uma competência substitui toda a
receita legada dessa competência no tenant (não apenas a da fonte que enviou).

## 10. Qualidade e reconciliação

**Gate de qualidade.** Cada linha com ERROR é rejeitada. Se a fração de linhas rejeitadas de
uma entidade passar do limite configurado para a fonte (padrão **0**), a carga inteira é
bloqueada e nada é publicado. WARNING e INFO não bloqueiam; ficam registrados na ingestão.

| Regra | Severidade | Entidade |
|---|---|---|
| `arquivo_obrigatorio_ausente`, `colunas_ausentes`, `mapping_invalido` (tipo, obrigatório, vocabulário) | ERROR | todas |
| `fk_inexistente_<campo>` (código sem cadastro) | ERROR | todas com referência |
| `plano_fora_do_contrato` | ERROR | beneficiário, vínculo, item de fatura, receita reconhecida |
| `vigencia_invertida`, `vigencia_sobreposta`, `preco_nao_positivo` | ERROR | vínculo, preço, empresa × contrato |
| `uf_invalida` | ERROR | beneficiário, prestador |
| `data_saida_antes_adesao` | ERROR | beneficiário |
| `evento_sem_data`, `competencia_invalida`, `glosa_maior_que_apresentado` | ERROR | evento |
| `valor_negativo` (fora de estorno/ajuste/desconto conforme a entidade) | ERROR | evento, fatura, item, recebimento, receitas, guia |
| `unidade_cobranca_inconsistente`, `fatura_total_inconsistente` | ERROR | fatura |
| `receita_nivel_ambiguo`, `receita_documento_duplicado` | ERROR | receita reconhecida |
| `granularidade_coparticipacao_incoerente`, `semantica_valor_pago_divergente` | ERROR | evento |
| `coparticipacao_guia_inexistente` | ERROR | coparticipação da guia |
| `evento_duplicado`, `receita_duplicada`, `chave_duplicada` (vale a última linha) | WARNING | todas |
| `receita_sem_cadastro` (preservada como não atribuída) | WARNING | receita reconhecida |
| `coparticipacao_acima_permitido`, `valor_pago_semantica_indeterminada`, `despesa_liquida_inconsistente` | WARNING | evento |
| `coparticipacao_competencia_divergente`, `coparticipacao_guia_divergente` | WARNING | coparticipação da guia |
| `coparticipacao_guia_parcial`, `arquivo_opcional_ausente`, `cobertura_<campo>`, `volume` | INFO | — |

**Reconciliação** (depois de publicar na camada analítica, na mesma transação; FAIL = nada é
publicado):

| Verificação | O que garante | Resultado |
|---|---|---|
| contagem recebidas = válidas + rejeitadas + duplicadas | nenhuma linha perdida | FAIL se ≠ |
| eventos e valor apresentado: arquivo × carga × camada analítica, por competência | carga completa | FAIL se ≠ |
| despesa líquida: eventos × camada analítica; por contrato + não atribuída = total; por beneficiário = total | despesa sem perda nem duplicação | FAIL se ≠ |
| receita: fonte única; reconhecida × níveis; reconhecida × legada; por plano; por contrato; empresa × contratos | receita sem duplicidade | FAIL / WARNING explicado |
| documento em dois níveis | receita não contada duas vezes | FAIL |
| itens de fatura × total do documento | documento consistente | FAIL |
| vidas por contrato × exposição pelo vínculo vigente | vidas históricas | FAIL |
| coparticipação: recálculo guia a guia × camada analítica | cabeçalho e itens não somados | FAIL se ≠ |
| guia × itens divergentes | divergência identificada | WARNING |
| faturado × recebido; coparticipação apurada × faturada | não equivalência declarada | INFO |

**Dados insuficientes**: a ausência de uma entidade opcional não bloqueia o produto. As
capacidades que dependem dela ficam indisponíveis ou parciais (seção 11).

## 11. Matriz de obrigatoriedade e capacidades

| Entidade | Arquivo (v2) | Grupo | Granularidade | Chave de negócio | Obrigatoriedade | Carga | Depende de | Capacidades |
|---|---|---|---|---|---|---|---|---|
| `especialidade` | `especialidades.csv` | Cadastros | 1 linha por especialidade | codigo | Obrigatória (arquivo exigido no pacote) | UPSERT | nenhuma (1ª da ordem) | todas (classificação de procedimento e prestador) |
| `plano` | `planos.csv` | Cadastros | 1 linha por plano | codigo | Obrigatória | UPSERT | nenhuma | todas; sinistralidade por plano; receita legada |
| `contrato` | `contratos.csv` | Cadastros | 1 linha por contrato | codigo | Obrigatória | UPSERT | nenhuma | Contract Intelligence; sinistralidade contratual (com receita atribuída) |
| `empresa` | `empresas.csv` | Cadastros | 1 linha por empresa | codigo | Opcional | UPSERT | nenhuma | agrupamento de contratos; receita consolidada por empresa; sinistralidade da empresa |
| `prestador` | `prestadores.csv` | Cadastros | 1 linha por prestador | codigo | Obrigatória | UPSERT | especialidade | Provider Intelligence; rede na investigação de custos |
| `procedimento` | `procedimentos.csv` | Cadastros | 1 linha por código de procedimento | codigo | Obrigatória | UPSERT | especialidade | análises por procedimento; mix; preço contratado |
| `beneficiario` | `beneficiarios.csv` | Cadastros | 1 linha por beneficiário | codigo | Obrigatória | UPSERT | plano, contrato, plano_contrato | Beneficiary Intelligence; vidas; perfil etário; coortes |
| `plano_contrato` | `plano_contratos.csv` | Relacionamentos e históricos | 1 linha por par contrato × plano | contrato_codigo + plano_codigo | Obrigatória | UPSERT | plano, contrato | integridade do beneficiário, vínculo, item de fatura e receita |
| `empresa_contrato` | `empresa_contratos.csv` | Relacionamentos e históricos | 1 linha por período de associação | contrato_codigo + papel + vigencia_inicio | Opcional (exigida se houver empresa) | UPSERT | empresa, contrato | receita/sinistralidade da empresa; regra de receita sem detalhamento |
| `vinculo_beneficiario` | `vinculos.csv` | Relacionamentos e históricos | 1 linha por período de vínculo | beneficiario_codigo + vigencia_inicio | Opcional — recomendada | UPSERT | beneficiario, contrato, plano, plano_contrato | atribuição histórica da despesa a contrato/plano; vidas históricas por contrato |
| `fatura` | `faturas.csv` | Financeiro | 1 linha por documento | numero_documento | Opcional | UPSERT | contrato ou empresa | faturado × recebido (transparência) |
| `fatura_item` | `fatura_itens.csv` | Financeiro | 1 linha por item do documento | numero_documento + numero_item | Opcional | UPSERT | fatura | composição do faturado; coparticipação FATURADA |
| `recebimento` | `recebimentos.csv` | Financeiro | 1 linha por baixa | numero_recebimento | Opcional | UPSERT | fatura (se informada) | faturado × recebido |
| `receita_reconhecida` | `receitas_reconhecidas.csv` | Financeiro | 1 linha por lançamento reconhecido | competencia + source_record_id | Condicional — esta OU `receita` para sinistralidade; exigida para sinistralidade de contrato/empresa | COMPETENCIA_SNAPSHOT | contrato, plano, empresa (quando informados) | sinistralidade da operadora; sinistralidade contratual e da empresa |
| `receita` | `receitas.csv` | Financeiro | competência × plano | competencia + plano_codigo | Condicional — esta OU `receita_reconhecida` para sinistralidade | COMPETENCIA_SNAPSHOT | plano | sinistralidade da operadora e por plano (fonte legada) |
| `evento_assistencial` | `eventos.csv` | Assistencial | 1 linha por ITEM de conta | source_record_id | Obrigatória | COMPETENCIA_SNAPSHOT | beneficiario, prestador, procedimento (e vínculos, se houver) | todas as análises de despesa |
| `coparticipacao_guia` | `coparticipacoes_guia.csv` | Assistencial | 1 linha por lançamento de coparticipação da guia | source_record_id | Opcional — só quando a origem apura por guia | COMPETENCIA_SNAPSHOT | evento_assistencial (os itens da guia) | coparticipação consolidada quando não há detalhe por item |
| `preco_contratado` | `precos.csv` | Assistencial | 1 linha por vigência de preço | prestador_codigo + procedimento_codigo + vigencia_inicio | Opcional | UPSERT | prestador, procedimento | efeito "preço contratual" (reajuste com evidência) na investigação de custos |

**Capacidades do produto × dados** — prontidão calculada pelo W2Health a cada carga. Sem um
dado **exigido**, a capacidade fica indisponível (NOT_READY); sem um **desejável**, fica
parcial (PARTIAL). "Camada analítica construída" = a carga publicou ao menos um evento.

| Capacidade | Exige | Desejável | Sem os dados |
|---|---|---|---|
| Visão executiva (`executive_overview`) | eventos, receita (legada **ou** reconhecida > 0), camada analítica | — | indisponível sem receita |
| Sinistralidade (`loss_ratio_intelligence`) | eventos, receita, camada analítica | — | indisponível sem receita |
| Insights (`insights`) | eventos, receita, camada analítica | — | indisponível sem receita |
| Composição financeira (`financial_composition`) | eventos, receita, camada analítica | glosa por item; coparticipação (item **ou** guia) | parcial; glosa/coparticipação = 0 |
| Explicações avançadas (`advanced_explanations`) | eventos, beneficiários, camada analítica | data de saída da carteira; perfil de utilização do procedimento | parcial |
| Contratos (`contract_intelligence`) | eventos, beneficiários, contratos com beneficiários, camada analítica | receita reconhecida atribuída a contrato | parcial: sem sinistralidade de contrato (motivo exibido); vidas, despesa e concentração seguem |
| Prestadores (`provider_intelligence`) | eventos, prestadores, camada analítica | — | — |
| Beneficiários (`beneficiary_intelligence`) | eventos, beneficiários, camada analítica | — | — |
| Alertas (`alerts`) | eventos, camada analítica | — | — |

Fora da prontidão (a investigação de custos sinaliza no próprio resultado): vínculo
histórico, preço contratado, estabelecimento e solicitante.

Consequências práticas:

- Sem receita (legada ou reconhecida): não há sinistralidade.
- Sem receita reconhecida **atribuída** a contrato: não há sinistralidade de contrato.
- Sem coparticipação por item: análises por procedimento ficam sem coparticipação; a da guia
  entra só no consolidado (nunca é atribuída a procedimentos).
- Sem histórico de vínculos: a despesa é atribuída pelo cadastro atual dentro de
  adesão/saída; mudanças de contrato no passado não são reconstituídas. A prontidão **não**
  sinaliza essa ausência automaticamente (AUD-14).
- Sem competência de apresentação: sem estimativa de completude/IBNR.

## 12. Exemplos para desenvolvedores

Pacote fictício completo e consistente (mesmos códigos em todos os arquivos), no layout v2.
Ele foi **validado pelo mesmo caminho do pipeline até o gate de qualidade** (leitura dos
arquivos, mapping v2, derivação canônica e Data Quality): 16 arquivos, 0 ERROR, 0 WARNING.
Cópia em `data_platform/examples/layout_v1_1/`.

O que o pacote demonstra:

1. **Receita por contrato** — `RR-202603-001` (CT-1001 × PL-ESS, documento `FAT-CT1001-202603`)
   e `RR-202603-002` (CT-1002 × PL-ESS).
2. **Receita consolidada por empresa** — `RR-202603-003` (EMP-BETA, sem detalhamento; documento
   `FAT-EMPBETA-202603` de unidade `empresa`). CT-2001 fica **sem sinistralidade de contrato**
   (`sem_receita_atribuida`), e a EMP-BETA tem sinistralidade de empresa.
3. **Vínculo histórico** — BEN-0002 esteve em CT-1001 até 28/02/2026 e está em CT-1002 desde
   01/03/2026. O atendimento de 15/02/2026 (IT-0001) é despesa de CT-1001, mesmo que o
   cadastro atual diga CT-1002.
4. **Evento vinculado ao beneficiário** — IT-0002…IT-0007.
5. **Coparticipação por item** — guia G-1001 (20,00 + 6,00), sem lançamento de guia.
6. **Coparticipação por guia** — guia G-1002: itens com `granularidade_copart = guia` e
   coparticipação vazia; lançamento `CG-0001` de 24,00.
7. **Guia com cabeçalho e itens reconciliados** — G-1003: itens 20,00 + 6,00 e lançamento
   `CG-0002` de 26,00 → vale 26,00 (não 52,00).

Resultado esperado em mar/2026: apresentado − glosa R$ 370,00; coparticipação R$ 76,00
(26 + 24 + 26); despesa líquida R$ 294,00; receita reconhecida R$ 900,00; faturado R$ 620,00;
recebido R$ 320,00. A coparticipação **faturada** de 20,00 (item 2 de `FAT-CT1001-202603`)
corresponde à apurada em fev (IT-0001) — apurado e faturado em competências diferentes.

**`especialidades.csv`**

```csv
cod_especialidade;nome_especialidade;grupo
CLI;Clínica médica;clinica
CAR;Cardiologia;clinica
```

**`planos.csv`**

```csv
cod_plano;nome_plano;segmentacao;coparticipacao;perc_coparticipacao
PL-ESS;Plano Essencial;completo;S;
PL-SUP;Plano Superior;completo;N;
```

**`contratos.csv`**

```csv
cod_contrato;descricao_contrato;tipo_contrato
CT-1001;Alfa Indústria - matriz;Empresarial
CT-1002;Alfa Indústria - filial;Empresarial
CT-2001;Associação Beta;Adesao
```

**`plano_contratos.csv`**

```csv
cod_contrato;cod_plano
CT-1001;PL-ESS
CT-1001;PL-SUP
CT-1002;PL-ESS
CT-2001;PL-ESS
```

**`empresas.csv`**

```csv
cod_empresa;nome_empresa;tipo_empresa;situacao
EMP-ALFA;Alfa Indústria (fictícia);empresarial;ativa
EMP-BETA;Associação Beta (fictícia);adesao;ativa
```

**`empresa_contratos.csv`**

```csv
cod_empresa;cod_contrato;papel;dt_inicio;dt_fim
EMP-ALFA;CT-1001;contratante;01/01/2025;
EMP-ALFA;CT-1002;contratante;01/01/2025;
EMP-BETA;CT-2001;;01/01/2025;
```

**`prestadores.csv`**

```csv
cod_prestador;razao_social;tipo;municipio;uf;cod_especialidade_principal
PR-001;Clínica Exemplo (fictícia);clinica;Campinas;SP;CLI
PR-002;Hospital Exemplo (fictício);hospital;Campinas;SP;CAR
```

**`procedimentos.csv`**

```csv
cod_procedimento;descricao;cod_especialidade;grupo;perfil
P-10101;Consulta em consultório;CLI;Consultas;recorrente
P-40301;Hemograma completo;CLI;Exames laboratoriais;recorrente
P-40302;Glicemia;CLI;Exames laboratoriais;recorrente
```

**`beneficiarios.csv`**

```csv
matricula;sexo;dt_nascimento;cod_plano;cod_contrato;municipio;uf;dt_adesao;dt_cancelamento
BEN-0001;F;10/05/1980;PL-ESS;CT-1001;Campinas;SP;01/01/2025;
BEN-0002;M;22/08/1975;PL-ESS;CT-1002;Campinas;SP;01/01/2025;
BEN-0003;F;03/02/1990;PL-ESS;CT-2001;Campinas;SP;01/01/2025;
```

**`vinculos.csv`**

```csv
matricula;cod_contrato;cod_plano;dt_inicio;dt_fim
BEN-0002;CT-1001;PL-ESS;01/01/2025;01/03/2026
BEN-0002;CT-1002;PL-ESS;01/03/2026;
```

**`faturas.csv`**

```csv
nr_documento;unidade;cod_contrato;cod_empresa;competencia;dt_emissao;dt_vencimento;vl_bruto;vl_desconto;vl_acrescimo;vl_total;situacao
FAT-CT1001-202603;contrato;CT-1001;;2026-03;20/02/2026;10/03/2026;320,00;0,00;0,00;320,00;emitida
FAT-EMPBETA-202603;empresa;;EMP-BETA;2026-03;20/02/2026;10/03/2026;300,00;0,00;0,00;300,00;emitida
```

**`fatura_itens.csv`**

```csv
nr_documento;nr_item;natureza;cod_contrato;cod_plano;competencia_ref;qtd_vidas;vl_item
FAT-CT1001-202603;1;mensalidade;CT-1001;PL-ESS;2026-03;1;300,00
FAT-CT1001-202603;2;coparticipacao;CT-1001;PL-ESS;2026-02;;20,00
FAT-EMPBETA-202603;1;mensalidade;;;2026-03;1;300,00
```

**`recebimentos.csv`**

```csv
nr_baixa;nr_documento;dt_pagamento;vl_pago
RC-0001;FAT-CT1001-202603;10/03/2026;320,00
```

**`receitas_reconhecidas.csv`**

```csv
id_lancamento;competencia;cod_contrato;cod_plano;cod_empresa;natureza;nr_documento;qtd_vidas;vl_reconhecido
RR-202603-001;2026-03;CT-1001;PL-ESS;;contraprestacao;FAT-CT1001-202603;1;300,00
RR-202603-002;2026-03;CT-1002;PL-ESS;;contraprestacao;;1;300,00
RR-202603-003;2026-03;;;EMP-BETA;contraprestacao;FAT-EMPBETA-202603;1;300,00
```

**`eventos.csv`**

```csv
id_item;matricula;cod_prestador;cod_procedimento;dt_atendimento;tipo_guia;qtd;vl_apresentado;vl_glosa;vl_pago;vl_coparticipacao;nr_guia;granularidade_copart
IT-0001;BEN-0002;PR-001;P-10101;15/02/2026;1;1;100,00;0,00;100,00;20,00;G-1000;item
IT-0002;BEN-0001;PR-001;P-10101;05/03/2026;1;1;100,00;0,00;100,00;20,00;G-1001;item
IT-0003;BEN-0001;PR-001;P-40301;05/03/2026;2;1;30,00;0,00;30,00;6,00;G-1001;item
IT-0004;BEN-0002;PR-001;P-10101;12/03/2026;1;1;100,00;10,00;90,00;;G-1002;guia
IT-0005;BEN-0002;PR-001;P-40302;12/03/2026;2;1;20,00;0,00;20,00;;G-1002;guia
IT-0006;BEN-0003;PR-002;P-10101;18/03/2026;1;1;100,00;0,00;100,00;20,00;G-1003;item
IT-0007;BEN-0003;PR-002;P-40301;18/03/2026;2;1;30,00;0,00;30,00;6,00;G-1003;item
```

**`coparticipacoes_guia.csv`**

```csv
id_lancamento;nr_guia;competencia;vl_coparticipacao;natureza
CG-0001;G-1002;2026-03;24,00;normal
CG-0002;G-1003;2026-03;26,00;normal
```

## 13. Glossário

| Termo | Significado |
|---|---|
| Apurada (coparticipação) | Valor calculado pelo sistema de gestão da operadora e enviado ao W2Health |
| Aprovado (`valor_pago`) | Apresentado − glosado, antes da coparticipação; não é o valor pago em caixa |
| Competência | Mês de referência de um fato (1º dia do mês) |
| Competência analítica | Competência da despesa usada nos indicadores (no layout v2: mês do atendimento) |
| Despesa líquida | Apresentado − glosado − coparticipação |
| Fonte | Origem de dados cadastrada no W2Health, ligada a um mapping |
| Granularidade | Nível em que um valor é informado (item ou guia) |
| Item | Linha de conta médica: um procedimento de um atendimento |
| Lançamento | Registro financeiro com identificador próprio (receita reconhecida, coparticipação da guia) |
| Mapping | Tradução versionada das colunas do arquivo para o modelo canônico |
| Não atribuída | Despesa sem vínculo vigente, ou receita sem correspondência cadastral |
| Nível de atribuição | Contrato × plano, contrato, empresa ou não atribuída (receita) |
| Pacote | Conjunto de arquivos CSV enviados numa carga |
| Rateio | Distribuição de um valor por regra arbitrária — proibido no W2Health |
| Snapshot por competência | Reenviar uma competência substitui a anterior da mesma fonte |
| UPSERT | Insere o que é novo e atualiza o que já existe pela chave de negócio |
| Vigência | Intervalo [início, fim) de validade; fim vazio = vigente |

## 14. Status e divergências

O layout V1.1 está **CANDIDATO — NÃO HOMOLOGADO**. Divergências bloqueantes e importantes,
com arquivos envolvidos e correções recomendadas, estão em
[W2HEALTH_AUDITORIA_CONTRATO_CANONICO_V1_1.md](W2HEALTH_AUDITORIA_CONTRATO_CANONICO_V1_1.md).
As que afetam diretamente quem desenvolve um extrator:

- **AUD-01** — enviar sempre `sexo` (o banco exige, embora o layout o marque como opcional).
- **AUD-02** — código do beneficiário com no máximo **16** caracteres.
- **AUD-03** — estornos de item, competência de apresentação, número de conta, unidade,
  especialidade do item, estabelecimento e solicitante só chegam com um mapping próprio da
  origem (o layout v2 não os transporta).
- **AUD-04** — nunca usar ponto como separador decimal.
- **AUD-05** — a coparticipação por guia e o layout v2 ainda não estão publicados no ambiente
  de homologação (aguardam publicação da versão).
