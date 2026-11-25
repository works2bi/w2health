# Pacote de exemplo — Layout Canônico V1.1 (fictício)

Pacote completo e consistente no layout do mapping `generic_operator` **v2**
(`data_platform/mappings/generic_operator_v2.yaml`): os mesmos códigos fictícios em todos os
arquivos. Nenhum dado real de pessoa ou de operadora.

Validado pelo mesmo caminho do pipeline até o gate de qualidade (validação de arquivo →
mapping v2 → derivação canônica → Data Quality): **16 arquivos, 0 ERROR, 0 WARNING**.

| Demonstra | Onde |
|---|---|
| Receita por contrato | `receitas_reconhecidas.csv` RR-202603-001 (CT-1001 × PL-ESS) e RR-202603-002 (CT-1002 × PL-ESS) |
| Receita consolidada por empresa (sem detalhamento) | RR-202603-003 (EMP-BETA) + fatura `FAT-EMPBETA-202603` de unidade `empresa` |
| Beneficiário com vínculo histórico | BEN-0002: CT-1001 até 28/02/2026, CT-1002 desde 01/03/2026 (`vinculos.csv`) |
| Evento vinculado ao beneficiário | `eventos.csv` (IT-0001 em fev → despesa de CT-1001) |
| Coparticipação por item | guia G-1001 (20,00 + 6,00) |
| Coparticipação por guia | guia G-1002 (itens `guia`, lançamento CG-0001 de 24,00) |
| Guia com cabeçalho e itens reconciliados | guia G-1003 (itens 20,00 + 6,00 = lançamento CG-0002 de 26,00 → vale 26,00) |
| Apurado ≠ faturado | coparticipação faturada de 20,00 em mar (item 2 de `FAT-CT1001-202603`) refere-se à apurada em fev |

Totais esperados em mar/2026: apresentado − glosa R$ 370,00; coparticipação R$ 76,00; despesa
líquida R$ 294,00; receita reconhecida R$ 900,00; faturado R$ 620,00; recebido R$ 320,00.

Documentação: [docs/W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md](../../../docs/W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md).
