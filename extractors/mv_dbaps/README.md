# Extrator MV Soul (DBAPS) → W2Health

Roda na máquina que alcança a base do cliente (VPN). Gera, por tenant, o pacote que o
W2Health carrega com o mapping [`mv_dbaps_v1`](../../data_platform/mappings/mv_dbaps_v1.yaml),
e os **big numbers** que o cliente confere antes de qualquer análise. Regras de origem:
[docs/MAPEAMENTO_MV_DBAPS.md](../../docs/MAPEAMENTO_MV_DBAPS.md).

## Instalar

```
pip install -r requirements.txt
```

Senha com verificador antigo (DPY-3015) exige o Oracle Instant Client (modo thick):
informe `instant_client: C:\caminho\instantclient_23_0` no `mv.env` ou a variável
`ORACLE_INSTANT_CLIENT`.

## Credenciais (nunca no git)

`mv.env` (aceita `chave: valor` ou `chave=valor`):

```
host: 10.0.0.1
porta: 1521
database/service name: servico.dominio
user: usuario_leitura
password: ...
instant_client: C:\oracle\instantclient_23_0
```

`s3.env`: ver [s3.env.example](s3.env.example).

## Operadora = tenant

O extrator lê a operadora da base em `DBAMV.MULTI_EMPRESAS` × `DBAMV.MULTI_EMPRESAS_MV_SAUDE`
(só colunas de identificação: a tabela MV Saúde guarda senhas e tokens, que nunca são lidos).
O **registro ANS** (`NR_ANS`) é único e identifica a operadora: o tenant padrão é
`ans-<registro>` e a plataforma nunca cria dois tenants para o mesmo registro. Base com mais de
uma operadora: informe `--empresa <CD_MULTI_EMPRESA>`; os fatos são filtrados por ela.

Na plataforma, **Plataforma Works2Data → Cargas** lista os pacotes da landing (em DEV,
`var/landing` montada no backend) e converte a carga nova em tenant: cria o tenant, a fonte
`mv_dbaps` e enfileira cadastros + uma competência por vez.

## Rodar

```
# carga histórica (uma vez por cliente)
python extract.py --de 2024-01 --ate 2026-11 --env mv.env --saida ../../var/landing

# rotina: só os 3 últimos meses (reauditoria e faturas abertas mudam o passado recente) + S3
python extract.py --meses 3 --env mv.env --s3 --s3-env s3.env

# sem os cadastros (já carregados), com menos carga na base
python extract.py --meses 1 --sem-cadastros --conexoes 2
```

Saída em `<saida>/<tenant>/mv_dbaps/<execução>/`:

```
operadora.json                a operadora da base (nome, razão social, CNPJ, registro ANS)
manifest.json                 contagens, sha256 e big numbers por competência (gravado por último)
bignumbers.csv                a tabela que vai para o cliente conferir
cadastros/                    especialidades, planos, contratos, plano_contratos,
                              prestadores, procedimentos, beneficiarios
competencia=AAAA-MM/
  eventos.csv                 itens que entram no cálculo (liberado, em auditoria, glosado)
  eventos_fora_calculo.csv    cancelados e fora do escopo (odonto, saúde ocupacional): exibição
  receitas_reconhecidas.csv   contraprestação por contrato × plano (sem rateio)
  faturas.csv                 títulos de mensalidade (emitida / cancelada): faturamento emitido
```

No S3: `s3://<bucket>/tenant/<tenant>/landing/mv_dbaps/<execução>/…`, com cifragem no servidor.

## Big numbers: o que o cliente confere

| Número | Origem no MV |
|---|---|
| Faturamento emitido | Σ `MENS_CONTRATO.VL_MENSALIDADE` dos títulos da competência com status `emitida` (cancelados vêm como `cancelada`) |
| Receita de contraprestação | Σ lançamentos de contraprestação (`config.LCTOS_CONTRAPRESTACAO`) |
| Contas médicas: apresentado e pago | Σ `VL_CONTA` / `VL_PAGO` da equipe (ambulatorial + hospitalar), pela competência da fatura do prestador, sem itens cancelados |
| Glosa | Σ por linha de max(apresentado − pago, 0) |

Se esses números não baterem com os relatórios do cliente na mesma competência, a
extração não serve: corrigir o de-para antes de mostrar o produto.

## Garantias

- **Somente leitura**: a sessão abre com `SET TRANSACTION READ ONLY` e aparece no
  `V$SESSION` do cliente como `w2health-extrator` (visível para a TI do cliente).
- **Sem dado pessoal**: matrícula vira `HMAC-SHA256(sal)` com 16 caracteres; o sal fica em
  `~/.w2health/<tenant>.sal` e nunca sai da máquina. Data de nascimento truncada no mês.
  Nome, CPF, endereço, e-mail e senha não são selecionados.
- **Desempenho**: lista as faturas do período e puxa **uma fatura por vez**, descendo por
  chave e índice (LOTE → remessa/conta → itens → equipe); receita e faturamento por
  competência pelo índice (NR_ANO, NR_MES). Nenhuma varredura das tabelas de 20+ milhões de
  linhas. N workers (`--conexoes`, padrão 4), um por conexão, puxam tarefas de uma fila.
- **Sem consulta extra de conferência**: os big numbers são somados das próprias linhas
  extraídas, no Python. A conferência que vale é contra os relatórios do cliente.
