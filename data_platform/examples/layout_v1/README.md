# Exemplos do layout V1 — arquivos opcionais (fictícios)

Arquivos **fictícios** no layout do mapping `data_platform/mappings/generic_operator_v1.yaml`
(separador `;`, decimal com vírgula, datas `dd/mm/aaaa`, competências `aaaa-mm`). Servem de
referência para o desenvolvimento de extratores — complementam o pacote base
(`../generic_operator/`), que traz especialidades, planos, contratos, plano × contrato,
prestadores, procedimentos, beneficiários, receitas por plano e eventos.

Nenhum nome de tabela/coluna de ERP aparece aqui: o extrator de cada origem entrega estes
layouts (ou um mapping próprio para o mesmo contrato canônico).

| Arquivo | Entidade canônica | O que mostra |
|---|---|---|
| `empresas.csv` | `empresa` | duas empresas; sem CNPJ |
| `empresa_contratos.csv` | `empresa_contrato` | uma empresa com 2 contratos; papel `contratante` |
| `faturas.csv` | `fatura` | cobrança direta (contrato, com acréscimo) e consolidada (empresa) |
| `fatura_itens.csv` | `fatura_item` | itens por contrato × plano + item de acréscimo; Σ itens = total |
| `recebimentos.csv` | `recebimento` | baixa do documento (caixa) |
| `receitas_reconhecidas.csv` | `receita_reconhecida` | detalhada por contrato × plano e consolidada da empresa SEM detalhamento |
| `vinculos.csv` | `vinculo_beneficiario` | troca de contrato em 01/04/2026, sem sobreposição |
| `precos.csv` | `preco_contratado` | reajuste de tabela de +10% com nova vigência |
| `eventos_coparticipacao.csv` | `evento_assistencial` (layout **v2**) | itens com coparticipação no item (G-0001), só na guia (G-0002), parcial (G-0003), zero informado (G-0004) e não informada (G-0005) |
| `coparticipacoes_guia.csv` | `coparticipacao_guia` (layout **v2**) | guia reconciliada, só guia, parcial; estorno e ajuste com id próprio |
| `invalidos/*.csv` | — | exemplos que a carga BARRA: granularidade `guia` com valor no item, `vl_pago` líquido com mapping "antes", vocabulário inválido, guia inexistente, negativo em lançamento normal, competência em formato errado |

Os dois arquivos de coparticipação seguem `data_platform/mappings/generic_operator_v2.yaml`
(eventos com `nr_guia` e `granularidade_copart`; arquivo opcional `coparticipacoes_guia.csv`).
São verificados por `backend/tests/test_coparticipacao_layout.py`. Regras:
[docs/COPARTICIPACAO_V1.md](../../../docs/COPARTICIPACAO_V1.md).

Linhas de `invalidos/` e a regra que as barra (todas ERROR — a carga é bloqueada):

| Arquivo · linha | Problema | Regra |
|---|---|---|
| `eventos_coparticipacao.csv` · IT-9001 | granularidade `guia` com coparticipação no item | `granularidade_coparticipacao_incoerente` |
| `eventos_coparticipacao.csv` · IT-9002 | `vl_pago` 80 = 100 − 20 (líquido) com o mapping declarando `antes_coparticipacao` | `semantica_valor_pago_divergente` |
| `eventos_coparticipacao.csv` · IT-9003 | granularidade `procedimento` (fora do vocabulário) | `mapping_invalido` |
| `coparticipacoes_guia.csv` · COP-9001 | guia `G-9999` sem nenhum item carregado | `coparticipacao_guia_inexistente` |
| `coparticipacoes_guia.csv` · COP-9002 | valor negativo em lançamento `normal` | `valor_negativo` |
| `coparticipacoes_guia.csv` · COP-9003 | competência `03/2026` (formato é `aaaa-mm`) | `mapping_invalido` |
| `coparticipacoes_guia.csv` · COP-9004 | natureza `desconto` (fora do vocabulário) | `mapping_invalido` |

Regras que estes arquivos respeitam (e que a carga verifica): ver
[docs/MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md](../../../docs/MODELO_CANONICO_V1_OFICIAL_CANDIDATO.md)
e [docs/REGRAS_RECEITA_E_FATURAMENTO.md](../../../docs/REGRAS_RECEITA_E_FATURAMENTO.md).
