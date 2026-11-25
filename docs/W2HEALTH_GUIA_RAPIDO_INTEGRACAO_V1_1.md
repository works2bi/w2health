# W2Health — Guia Rápido de Integração V1.1

> 06/11/2026 · Status **CANDIDATO — NÃO HOMOLOGADO**. Público: desenvolvedores de integradores.
> Este guia resume o [Layout Canônico V1.1](W2HEALTH_LAYOUT_CANONICO_V1_1_INTEGRADORES.md), que
> é a referência completa. Exemplo de pacote válido: `data_platform/examples/layout_v1_1/`.

## 1. Visão geral

O W2Health recebe da operadora **arquivos CSV** (um por entidade) num **pacote**. Cada fonte
de dados está ligada a um mapping versionado; o layout de referência é o `generic_operator`
**v2**. O modelo é independente do sistema de origem: o extrator traduz os dados do sistema
de gestão para estes arquivos.

## 2. Fluxo de integração

```
Extrator da origem → pacote CSV → upload (API de ingestão, por fonte)
   → validação de arquivo → mapping → Data Quality (gate) → carga → camada analítica
   → reconciliação (FAIL = nada é publicado) → indicadores disponíveis
```

- Processamento assíncrono; o resultado da ingestão traz regras violadas (com amostra de
  linhas) e verificações de reconciliação.
- Linha com ERROR é rejeitada; com o limite padrão (0), qualquer rejeição bloqueia a carga.
- Pacote idêntico já publicado não é reprocessado.

## 3. Entidades e arquivos

| Grupo | Arquivo | Entidade | No pacote |
|---|---|---|---|
| Cadastros | `especialidades.csv` | especialidade | **obrigatório** |
| | `planos.csv` | plano | **obrigatório** |
| | `contratos.csv` | contrato | **obrigatório** |
| | `prestadores.csv` | prestador | **obrigatório** |
| | `procedimentos.csv` | procedimento | **obrigatório** |
| | `beneficiarios.csv` | beneficiario | **obrigatório** |
| | `empresas.csv` | empresa | opcional |
| Relacionamentos | `plano_contratos.csv` | plano_contrato | **obrigatório** |
| | `empresa_contratos.csv` | empresa_contrato | opcional (com empresa) |
| | `vinculos.csv` | vinculo_beneficiario | opcional, **recomendado** |
| Financeiro | `receitas_reconhecidas.csv` | receita_reconhecida | opcional\* |
| | `receitas.csv` | receita (legada) | opcional\* |
| | `faturas.csv`, `fatura_itens.csv`, `recebimentos.csv` | faturamento | opcional |
| Assistencial | `eventos.csv` | evento_assistencial | **obrigatório** |
| | `coparticipacoes_guia.csv` | coparticipacao_guia | opcional (origem que apura por guia) |
| | `precos.csv` | preco_contratado | opcional |

\* Para haver sinistralidade é preciso **uma** fonte de receita: reconhecida (preferida; a
única que permite sinistralidade de contrato e de empresa) ou legada por plano.

"Obrigatório no pacote" = o mapping exige o arquivo em toda carga. Cadastro sem alteração
pode vir só com o cabeçalho (zero linhas: nada muda, porque cadastros nunca são apagados por
ausência). Arquivo de 0 bytes é recusado.

## 4. Ordem recomendada de extração

1. Especialidades → planos → contratos → plano × contrato → empresas → empresa × contrato.
2. Prestadores → procedimentos → beneficiários → vínculos → preços contratados.
3. Receita (reconhecida e/ou legada) → faturas → itens de fatura → recebimentos.
4. Eventos (itens de conta) → coparticipação por guia.

O W2Health já carrega nessa ordem dentro do pacote. A ordem importa entre pacotes: uma
referência precisa existir no mesmo pacote ou num anterior.

## 5. Formato

CSV · UTF-8 · separador `;` · cabeçalho na 1ª linha · datas `dd/mm/aaaa` · competências
`aaaa-mm` · decimal com **vírgula** (o ponto é lido como milhar: `1234.56` vira 123456) ·
vazio = sem informação · 50 MB por arquivo, 20 arquivos por pacote. Sem nome, CPF ou CNS: o
código do beneficiário vem pseudonimizado e com no máximo 16 caracteres.

## 6. Regras financeiras essenciais

1. **Faturado ≠ receita reconhecida ≠ recebido.** Nunca somados.
2. **Receita sem rateio.** Cobrança consolidada da empresa sem detalhamento → uma linha no
   nível da empresa. O mesmo documento não pode vir consolidado e detalhado.
3. **Uma fonte de receita por competência** (reconhecida, senão legada). Se as duas vierem e
   diferirem, a sinistralidade da competência não é publicada.
4. **Despesa líquida = apresentado − glosado − coparticipação.** `vl_pago` é o aprovado.
   Declare no onboarding se o `vl_pago` da origem já vem líquido de coparticipação.
5. **Coparticipação já apurada**, por item (preferencial) e/ou por guia. O W2Health não
   calcula e não pede percentual do plano. Guia e itens nunca são somados: itens completos e
   iguais à guia → valem os itens; caso contrário vale a guia, sem distribuir entre
   procedimentos.
6. **Contrato da despesa = vínculo vigente na data do atendimento.** Envie o histórico de
   vínculos para que mudanças de contrato no passado não sejam perdidas.
7. **Sinistralidade de contrato** só com receita reconhecida atribuída ao contrato.
8. **Estornos e ajustes** são lançamentos próprios (com identificador próprio), nunca
   alteração silenciosa do original.
9. **Fatos por competência** (eventos, receitas, coparticipação da guia): reenviar a
   competência **inteira** substitui a anterior.

## 7. Checklist de homologação

**Antes da primeira carga**

- [ ] Fonte cadastrada no W2Health com o mapping da origem (layout v2 ou mapping próprio).
- [ ] Decisões de onboarding registradas: base da competência da despesa; semântica do
      `vl_pago`; granularidade da coparticipação; nível que vale quando guia e itens divergem.
- [ ] Códigos estáveis e únicos: beneficiário (≤ 16 caracteres, pseudonimizado), contrato,
      plano, prestador, procedimento, item de conta, guia, lançamento.
- [ ] `sexo` preenchido para todos os beneficiários (AUD-01).
- [ ] Nenhum valor com ponto decimal; nenhum `NULL`/`N/A` textual.
- [ ] Coparticipação: itens da guia com `granularidade_copart = guia` e valor vazio quando
      o valor estiver só na guia.

**Primeira carga (competência fechada)**

- [ ] Pacote completo de uma competência já conciliada na origem.
- [ ] Ingestão sem ERROR; WARNINGs revisados um a um.
- [ ] Reconciliação sem FAIL: contagens, despesa, receita, vidas e coparticipação.
- [ ] Totais conferidos com o sistema de origem: apresentado, glosa, coparticipação,
      despesa líquida, receita reconhecida, vidas por contrato.
- [ ] Contratos sem sinistralidade explicados pelo motivo exibido.

**Antes de liberar para produção**

- [ ] Reenvio da mesma competência sem duplicar nada.
- [ ] Carga incremental (competência seguinte) validada.
- [ ] Pendências bloqueantes da [auditoria](W2HEALTH_AUDITORIA_CONTRATO_CANONICO_V1_1.md)
      resolvidas (AUD-01, AUD-02, AUD-03, AUD-05).
