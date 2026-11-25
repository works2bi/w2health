# W2Health — Matriz de Entidades V1.1

> 06/11/2026 · Status **CANDIDATO — NÃO HOMOLOGADO**. Público: integradores e equipe W2Health.
> Detalhe de cada campo: [W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md](W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md) §4.
> Gerada a partir do contrato operacional, do mapping `generic_operator` v2 e dos metadados
> do banco. Capacidades × dados: [MATRIZ_CAPACIDADES_DADOS_V1.md](MATRIZ_CAPACIDADES_DADOS_V1.md).

## 1. Entidades, granularidade, chave, obrigatoriedade e dependências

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

Estratégia de carga: `UPSERT` = insere/atualiza pela chave, nada é apagado por ausência;
`COMPETENCIA_SNAPSHOT` = a competência reenviada substitui a anterior (da mesma fonte; na
receita legada, do tenant inteiro — AUD-08). Itens de fatura: substituídos por documento.

## 2. Campos e relacionamentos

| Entidade | Campos | Obrigatórios | Não transportados no v2 | Relacionamentos / cardinalidade |
|---|---|---|---|---|
| `especialidade` | 3 | 2 | 0 | 1 especialidade : N procedimentos; 1 : N prestadores (especialidade principal) |
| `plano` | 5 | 2 | 0 | Plano N:N contrato (`plano_contrato`); 1 plano : N beneficiários |
| `contrato` | 3 | 1 | 0 | Contrato N:N plano; 1 contrato : N beneficiários; empresa agrupa contratos (opcional) |
| `empresa` | 4 | 2 | 0 | 1 empresa : N contratos via `empresa_contrato` (histórico) |
| `prestador` | 6 | 5 | 0 | N prestadores : 1 especialidade principal; 1 prestador : N eventos (executante/estabelecimento/solicitante) |
| `procedimento` | 5 | 3 | 0 | N procedimentos : 1 especialidade; 1 : N eventos |
| `beneficiario` | 9 | 7 | 0 | N beneficiários : 1 par (contrato, plano) atual; histórico em `vinculo_beneficiario` |
| `plano_contrato` | 2 | 2 | 0 | N:N entre contrato e plano |
| `empresa_contrato` | 5 | 3 | 0 | N:N empresa × contrato no tempo; no máximo 1 contratante por contrato em cada data |
| `vinculo_beneficiario` | 6 | 4 | 1 | N vínculos : 1 beneficiário; cada período aponta para 1 par (contrato, plano) |
| `fatura` | 12 | 4 | 0 | 1 fatura : N itens : N recebimentos; unidade = contrato OU empresa |
| `fatura_item` | 8 | 3 | 0 | N itens : 1 fatura; opcional contrato × plano |
| `recebimento` | 5 | 3 | 1 | N recebimentos : 1 fatura (quando identificada) |
| `receita_reconhecida` | 9 | 3 | 0 | N lançamentos : 1 contrato (× plano) OU 1 empresa OU nenhum (não atribuída) |
| `receita` | 4 | 4 | 0 | N receitas : 1 plano |
| `evento_assistencial` | 22 | 7 | 8 | N itens : 1 beneficiário, 1 prestador, 1 procedimento; N itens : 1 guia (`numero_guia`) |
| `coparticipacao_guia` | 5 | 4 | 0 | N lançamentos : 1 guia; 1 guia : N itens (mesma fonte) |
| `preco_contratado` | 6 | 4 | 0 | N preços : 1 prestador × 1 procedimento |

Total: 18 entidades, 119 campos canônicos.

## 3. Ordem de carga

`especialidade` → `plano` → `contrato` → `plano_contrato` → `empresa` → `empresa_contrato` → `prestador` → `procedimento` → `beneficiario` → `vinculo_beneficiario` → `preco_contratado` → `receita` → `fatura` → `fatura_item` → `recebimento` → `receita_reconhecida` → `evento_assistencial` → `coparticipacao_guia`

Todos os arquivos de um pacote são carregados nessa ordem pelo W2Health. Referências podem
apontar para dados de pacotes anteriores do mesmo tenant.

## 4. Obrigatoriedade por objetivo

| Objetivo | Entidades necessárias |
|---|---|
| Cadastro | `especialidade`, `plano`, `contrato`, `plano_contrato`, `prestador`, `procedimento`, `beneficiario` |
| Análise de despesas | cadastro + `evento_assistencial` |
| Sinistralidade da operadora | despesas + `receita_reconhecida` **ou** `receita` (legada) |
| Sinistralidade de contrato | despesas + `receita_reconhecida` atribuída a contrato |
| Sinistralidade de empresa | + `empresa`, `empresa_contrato` |
| Histórico de contrato/plano | + `vinculo_beneficiario` (recomendado) |
| Coparticipação | no item (`evento_assistencial`) e/ou `coparticipacao_guia` |
| Faturado × recebido | `fatura`, `fatura_item`, `recebimento` |
| Reajuste com evidência de tabela | `preco_contratado` |
