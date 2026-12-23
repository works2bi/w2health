"""Extrator MV Soul (DBAPS) -> pacote W2Health (por tenant, por competência).

Uso (na máquina com acesso à base do cliente):

    python extract.py --de 2024-01 --ate 2026-11 --saida D:/extracoes   # carga histórica
    python extract.py --meses 3 --s3                                     # rotina (incremental)

O tenant é a operadora da base (DBAMV.MULTI_EMPRESAS x MULTI_EMPRESAS_MV_SAUDE): código
padrão `ans-<registro ANS>`; o pacote leva `operadora.json` para a plataforma identificar a
carga e convertê-la em tenant.

Como funciona (pensado para não pesar na base do cliente):
1. lista as FATURAS do período (tabela pequena);
2. fila de tarefas: uma por fatura (ambulatorial e hospitalar), uma por competência (receita e
   faturamento) e os cadastros. N workers (padrão 4), cada um com UMA conexão somente leitura,
   puxam tarefas da fila. Cada consulta desce por chave e índice: nunca varre as tabelas de
   20+ milhões de linhas;
3. as linhas são roteadas por competência e gravadas já pseudonimizadas; os BIG NUMBERS
   (faturamento, contas médicas, glosa, copart) são somados no próprio fluxo, sem consulta
   extra, e saem em bignumbers.csv para o cliente conferir contra os relatórios dele;
4. opcional: envia tudo para s3://<bucket>/tenant/<tenant>/landing/mv_dbaps/<execução>/.

Rotina: `--meses 3` reextrai só os 3 últimos meses (reauditoria e faturas ainda abertas
mudam o passado recente); o histórico é carregado uma vez.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import oracledb

import config as cfg
import queries as q

VERSAO = "mv_dbaps-1.2"
ARRAYSIZE = 20_000
D0 = Decimal("0")
CENTAVO = Decimal("0.01")


def cent(v):
    """Valor em centavos por LINHA (o MV guarda até 3 casas; o banco guarda 2): o big number
    é a soma das linhas já arredondadas, igual à soma que o banco fará."""
    return v.quantize(CENTAVO, rounding=ROUND_HALF_UP) if isinstance(v, Decimal) else v


# --------------------------------------------------------------------------- conexão
def ler_env(path: Path) -> dict[str, str]:
    """Aceita `chave=valor` e `chave: valor` (o mv.env atual usa dois-pontos)."""
    d: dict[str, str] = {}
    for linha in path.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        sep = "=" if "=" in linha.split(":", 1)[0] else ":"
        if sep not in linha:
            continue
        k, v = linha.split(sep, 1)
        d[k.strip().lower()] = v.strip()
    return d


class Conexao:
    def __init__(self, env: dict[str, str]):
        lib = env.get("instant_client") or os.environ.get("ORACLE_INSTANT_CLIENT")
        if lib and not getattr(Conexao, "_iniciado", False):
            oracledb.init_oracle_client(lib_dir=lib)  # modo thick (verificador de senha 10G)
            Conexao._iniciado = True
        oracledb.defaults.fetch_decimals = True  # dinheiro como Decimal, nunca float
        host = env["host"]
        porta = int(env.get("porta") or env.get("port") or 1521)
        servico = env.get("database/service name") or env.get("service") or env["service_name"]
        self.dsn = oracledb.makedsn(host, porta, service_name=servico)
        self.user = env.get("user") or env["usuario"]
        self.pwd = env.get("password") or env["senha"]

    def abrir(self):
        con = oracledb.connect(user=self.user, password=self.pwd, dsn=self.dsn, tcp_connect_timeout=20)
        con.module = "w2health-extrator"  # identificável no V$SESSION do cliente
        cur = con.cursor()
        cur.execute("SET TRANSACTION READ ONLY")
        cur.close()
        return con


def linhas(con, sql: str, **binds):
    """Gera (colunas, lote de linhas) sem carregar o resultado inteiro em memória."""
    cur = con.cursor()
    cur.arraysize = ARRAYSIZE
    cur.prefetchrows = ARRAYSIZE + 1
    cur.execute(sql, binds)
    cols = [d[0].lower() for d in cur.description]
    yield cols
    while True:
        lote = cur.fetchmany()
        if not lote:
            break
        yield lote
    cur.close()


# --------------------------------------------------------------------------- pseudonimização
class Pseudonimo:
    """HMAC-SHA256(sal, matrícula) -> 16 hex. O sal fica SÓ na máquina do extrator: sem ele
    ninguém (nem o W2Health) volta à matrícula. Mesmo sal = mesmo código entre extrações."""

    def __init__(self, caminho_sal: Path):
        if not caminho_sal.exists():
            caminho_sal.parent.mkdir(parents=True, exist_ok=True)
            caminho_sal.write_bytes(secrets.token_bytes(32))
            print(f"[sal] criado em {caminho_sal} — GUARDE: sem ele as próximas extrações "
                  "geram códigos diferentes", flush=True)
        self.sal = caminho_sal.read_bytes()
        self._cache: dict = {}

    def __call__(self, matricula) -> str:
        if matricula is None:
            return ""
        c = self._cache.get(matricula)
        if c is None:
            c = hmac.new(self.sal, str(matricula).encode(), hashlib.sha256).hexdigest()[:16].upper()
            self._cache[matricula] = c
        return c


# --------------------------------------------------------------------------- escrita
def fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return format(v.normalize(), "f") if v != v.to_integral() else str(int(v))
    return str(v)


class Arquivo:
    def __init__(self, path: Path, cols: list[str]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.cols, self.n = path, cols, 0
        self.fh = open(path, "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.fh, delimiter=";", lineterminator="\n")
        self.w.writerow(cols)

    def escrever(self, rows):
        self.w.writerows([[fmt(v) for v in r] for r in rows])
        self.n += len(rows)

    def fechar(self) -> dict:
        self.fh.close()
        return {"arquivo": self.path.name, "linhas": self.n, "bytes": self.path.stat().st_size,
                "sha256": sha256(self.path)}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def despejar(con, sql: str, destino: Path, transformar=None, **binds) -> dict:
    gen = linhas(con, sql, **binds)
    cols = next(gen)
    saida_cols = transformar.colunas(cols) if transformar else cols
    arq = Arquivo(destino, saida_cols)
    for lote in gen:
        arq.escrever(transformar(cols, lote) if transformar else lote)
    return arq.fechar()


# --------------------------------------------------------------------------- cadastros
class TrocaMatricula:
    """Substitui a coluna `matricula` pelo pseudônimo antes de gravar."""

    def __init__(self, pseud):
        self.pseud = pseud

    def colunas(self, cols):
        return cols

    def __call__(self, cols, lote):
        i = cols.index("matricula")
        out = []
        for r in lote:
            r = list(r)
            r[i] = self.pseud(r[i])
            out.append(r)
        return out


class ComEspecialidadePadrao:
    """O canônico exige especialidade no prestador e no procedimento; o MV não tem no
    procedimento. Ausente -> '0' (NAO INFORMADA), nunca inventada."""

    def __init__(self, coluna: str, cria: bool = False):
        self.coluna, self.cria = coluna, cria

    def colunas(self, cols):
        return cols + [self.coluna] if self.cria else cols

    def __call__(self, cols, lote):
        if self.cria:
            return [list(r) + ["0"] for r in lote]
        i = cols.index(self.coluna)
        return [[*(r[:i]), r[i] if r[i] is not None else "0", *(r[i + 1:])] for r in lote]


class Contratos:
    def colunas(self, cols):
        return cols + ["tipo_contrato"]

    def __call__(self, cols, lote):
        i = cols.index("tipo_contrato_origem")
        return [list(r) + [cfg.TIPO_CONTRATO.get(r[i], "")] for r in lote]


def extrair_cadastros(conn: Conexao, pasta: Path, pseud: Pseudonimo) -> list[dict]:
    con = conn.abrir()
    t = time.time()
    res = []
    res.append(despejar(con, q.ESPECIALIDADES, pasta / "especialidades.csv"))
    with open(pasta / "especialidades.csv", "a", encoding="utf-8", newline="") as fh:
        fh.write("0;NAO INFORMADA;\n")  # destino do "sem especialidade"
    res[-1].update(linhas=res[-1]["linhas"] + 1, sha256=sha256(pasta / "especialidades.csv"))
    res.append(despejar(con, q.PLANOS, pasta / "planos.csv"))
    res.append(despejar(con, q.CONTRATOS, pasta / "contratos.csv", Contratos()))
    res.append(despejar(con, q.PLANO_CONTRATOS, pasta / "plano_contratos.csv"))
    res.append(despejar(con, q.PRESTADORES, pasta / "prestadores.csv",
                        ComEspecialidadePadrao("cod_especialidade_principal")))
    res.append(despejar(con, q.PROCEDIMENTOS, pasta / "procedimentos.csv",
                        ComEspecialidadePadrao("cod_especialidade", cria=True)))
    res.append(despejar(con, q.BENEFICIARIOS, pasta / "beneficiarios.csv", TrocaMatricula(pseud)))
    con.close()
    print(f"[cadastros] {sum(r['linhas'] for r in res):,} linhas em {time.time() - t:.0f}s", flush=True)
    return res


# --------------------------------------------------------------------------- fatos
EVENTO_COLS = ["id_item", "matricula", "cod_prestador", "cod_estabelecimento", "cod_solicitante",
               "cod_procedimento", "cod_especialidade", "dt_atendimento", "competencia",
               "competencia_pagamento", "tipo_atendimento", "tipo_atendimento_origem", "carater",
               "qtd", "vl_apresentado", "vl_glosa", "vl_pago", "vl_coparticipacao",
               "granularidade_copart", "nr_guia", "nr_conta", "status", "situacao_auditoria",
               "repassado", "cod_motivo_glosa", "tipo_beneficiario", "origem", "natureza_lancamento",
               "competencia_apresentacao", "base_apresentacao"]
RECEITA_COLS = ["id_lancamento", "competencia", "cod_contrato", "cod_plano", "natureza",
                "qtd_vidas", "vl_reconhecido"]
FATURA_COLS = ["numero_documento", "unidade_cobranca", "contrato_codigo", "competencia_faturamento",
               "data_emissao", "data_vencimento", "valor_bruto", "status"]


class Totais:
    """Big numbers de contas médicas de uma competência x origem (cancelados fora)."""

    def __init__(self):
        self.apresentado = self.pago = self.glosa = self.copart = D0
        self.n = 0

    def somar(self, outro: "Totais"):
        self.apresentado += outro.apresentado
        self.pago += outro.pago
        self.glosa += outro.glosa
        self.copart += outro.copart
        self.n += outro.n


class Roteador:
    """Um arquivo por competência, aberto sob demanda; vários workers escrevem com trava."""

    def __init__(self, pasta: Path, nome: str, cols: list[str]):
        self.pasta, self.nome, self.cols, self.arqs = pasta, nome, cols, {}
        self.trava = threading.Lock()

    def escrever(self, comp: str, rows: list) -> None:
        if not rows:
            return
        with self.trava:
            a = self.arqs.get(comp)
            if a is None:
                a = self.arqs[comp] = Arquivo(self.pasta / f"competencia={comp}" / self.nome, self.cols)
            a.escrever(rows)

    def fechar(self) -> dict[str, dict]:
        return {c: a.fechar() for c, a in self.arqs.items()}


class Extracao:
    """Estado compartilhado: conexões por worker, arquivos de saída e big numbers."""

    def __init__(self, conn: Conexao, pasta: Path, pseud: Pseudonimo, empresa: int):
        self.conn, self.pasta, self.pseud, self.empresa = conn, pasta, pseud, empresa
        self.local = threading.local()
        self.conexoes: list = []
        self.trava = threading.Lock()
        self.calc = Roteador(pasta, "eventos.csv", EVENTO_COLS)
        self.fora = Roteador(pasta, "eventos_fora_calculo.csv", EVENTO_COLS)
        self.rec = Roteador(pasta, "receitas_reconhecidas.csv", RECEITA_COLS)
        self.fat = Roteador(pasta, "faturas.csv", FATURA_COLS)
        self.contas: dict[tuple[str, str], Totais] = {}   # (competência, AMB|HOS)
        self.contas_apr: dict[tuple[str, str], Totais] = {}  # (mês de apresentação, conta|fatura)
        self.receita: dict[str, Decimal] = {}
        self.pares_receita: set[tuple] = set()  # (contrato, plano) vistos na receita
        self.procs_eventos: set[str] = set()    # procedimentos usados na despesa
        self.faturamento: dict[str, Decimal] = {}
        self.linhas = 0
        self.t0 = time.time()

    def con(self):
        c = getattr(self.local, "con", None)
        if c is None:
            c = self.local.con = self.conn.abrir()
            with self.trava:
                self.conexoes.append(c)
        return c

    def fechar_conexoes(self):
        for c in self.conexoes:
            try:
                c.close()
            except oracledb.Error:
                pass

    def _contar(self, n: int):
        with self.trava:
            antes = self.linhas // 500_000
            self.linhas += n
            if self.linhas // 500_000 != antes:
                print(f"[fatos] {self.linhas:,} linhas ({time.time() - self.t0:.0f}s)", flush=True)

    # ---- despesa: uma fatura
    def eventos(self, origem: str, fatura: dict) -> None:
        sql = q.EVENTOS_AMB if origem == "AMB" else q.EVENTOS_HOS
        comp, comp_pag, fechada = fatura["competencia"], fatura["competencia_pagamento"], fatura["fatura_fechada"]
        tot = Totais()
        apr: dict[tuple[str, str], Totais] = {}
        apr_fatura = fatura.get("apresentacao_fatura") or comp
        calc, fora, procs = [], [], set()
        gen = linhas(self.con(), sql, fatura=fatura["cd_fatura"])
        ix = {c: i for i, c in enumerate(next(gen))}
        cancel_col = ix.get("cancelado")
        n = 0
        for lote in gen:
            for r in lote:
                ap = cent(r[ix["vl_apresentado"]] or D0)
                pg = cent(r[ix["vl_pago"]] or D0)
                cp = cent(r[ix["vl_coparticipacao"]])
                gl = ap - pg if ap > pg else D0
                cancelado = r[cancel_col] if cancel_col is not None else "N"
                status = cfg.status_item(cancelado, r[ix["situacao_auditoria"]], fechada)
                tipo_origem = r[ix["tipo_atendimento_origem"]]
                tipo = cfg.TIPO_ATENDIMENTO.get(tipo_origem)
                qtd = r[ix["qtd"]]
                # linha negativa do MV (estorno/acerto de conta): entra como AJUSTE, que o
                # canônico admite negativo; soma igual ao relatório do MV
                natureza = "ajuste" if ap < 0 or pg < 0 or (qtd is not None and qtd < 0) else "normal"
                procs.add(r[ix["cod_procedimento"]])
                apr_conta = r[ix["apresentacao_conta"]]
                comp_apr, base_apr = (apr_conta, "conta") if apr_conta else (apr_fatura, "fatura")
                linha = [r[ix["id_item"]], self.pseud(r[ix["matricula"]]), r[ix["cod_prestador"]],
                         r[ix["cod_estabelecimento"]], r[ix["cod_solicitante"]], r[ix["cod_procedimento"]],
                         r[ix["cod_especialidade"]], r[ix["dt_atendimento"]], comp, comp_pag,
                         tipo or "", tipo_origem, r[ix["carater"]],
                         int(qtd.to_integral_value()) if qtd is not None else None, ap, gl, pg, cp,
                         "item" if cp is not None else "", r[ix["nr_guia"]], r[ix["nr_conta"]], status,
                         r[ix["situacao_auditoria"]], r[ix["repassado"]], r[ix["cod_motivo_glosa"]],
                         r[ix["tipo_beneficiario"]], origem, natureza, comp_apr, base_apr]
                if cancelado != "S":  # universo do big number de contas médicas
                    tot.apresentado += ap
                    tot.pago += pg
                    tot.glosa += gl
                    tot.copart += cp or D0
                    tot.n += 1
                    t = apr.setdefault((comp_apr, base_apr), Totais())
                    t.apresentado += ap
                    t.pago += pg
                    t.glosa += gl
                    t.copart += cp or D0
                    t.n += 1
                (calc if tipo is not None and status in cfg.STATUS_CALCULO else fora).append(linha)
            self.calc.escrever(comp, calc)
            self.fora.escrever(comp, fora)
            n += len(lote)
            calc, fora = [], []
        with self.trava:
            self.contas.setdefault((comp, origem), Totais()).somar(tot)
            for k, t in apr.items():
                self.contas_apr.setdefault(k, Totais()).somar(t)
            self.procs_eventos |= procs
        self._contar(n)

    # ---- receita e faturamento: uma competência
    def receita_comp(self, comp: str) -> None:
        sql = q.RECEITA.format(lctos=",".join(str(c) for c in cfg.LCTOS_CONTRAPRESTACAO))
        gen = linhas(self.con(), sql, ano=comp[:4], mes=comp[5:], empresa=self.empresa)
        next(gen)
        total, n = D0, 0
        for lote in gen:
            rows = [[f"REC:{comp}:{c}:{p}", comp, c, p, "contraprestacao", vidas, cent(val)]
                    for c, p, vidas, val in lote]
            with self.trava:
                self.pares_receita.update((c, p) for c, p, _v, _x in lote if c is not None and p is not None)
            total += sum((r[6] or D0) for r in rows)
            self.rec.escrever(comp, rows)
            n += len(rows)
        with self.trava:
            self.receita[comp] = total
        self._contar(n)

    def faturamento_comp(self, comp: str) -> None:
        gen = linhas(self.con(), q.FATURAS_EMITIDAS, ano=comp[:4], mes=comp[5:], empresa=self.empresa)
        next(gen)
        total, n = D0, 0
        for lote in gen:
            rows = [[doc, "contrato", ctr, comp, emi, venc, cent(v), st] for doc, ctr, emi, venc, v, st in lote]
            total += sum((r[6] or D0) for r in rows if r[7] == "emitida")
            self.fat.escrever(comp, rows)
            n += len(rows)
        with self.trava:
            self.faturamento[comp] = total
        self._contar(n)


def identificar_operadora(conn: Conexao, empresa: int | None) -> dict:
    """A empresa MV Saúde da base = o tenant. Com mais de uma, exige --empresa."""
    con = conn.abrir()
    cur = con.cursor()
    cur.execute(q.OPERADORAS)
    cols = [d[0].lower() for d in cur.description]
    ops = [{c: (int(v) if isinstance(v, Decimal) else v) for c, v in zip(cols, r)} for r in cur]
    con.close()
    if empresa is not None:
        ops = [o for o in ops if o["cd_multi_empresa"] == empresa]
    if len(ops) != 1:
        lista = "; ".join(f"{o['cd_multi_empresa']} = {o['nome']}" for o in ops) or "nenhuma"
        raise SystemExit(f"informe --empresa (operadoras MV Saúde nesta base: {lista})")
    return ops[0]


def completar_plano_contratos(pasta: Path, pares: set[tuple], cad_res: list[dict]) -> None:
    """plano_contratos vem dos vínculos ATUAIS (USUARIO); a receita histórica tem pares
    contrato x plano que já não existem lá. Sem eles a receita seria rejeitada."""
    arq = pasta / "plano_contratos.csv"
    with open(arq, encoding="utf-8") as fh:
        existentes = {tuple(l.rstrip("\n").split(";")) for l in list(fh)[1:]}
    novos = sorted({(fmt(c), fmt(p)) for c, p in pares} - existentes)
    if novos:
        with open(arq, "a", encoding="utf-8", newline="") as fh:
            fh.writelines(f"{c};{p}\n" for c, p in novos)
    for r in cad_res:
        if r["arquivo"] == arq.name:
            r.update(linhas=r["linhas"] + len(novos), bytes=arq.stat().st_size, sha256=sha256(arq))
    print(f"[cadastros] plano_contratos: +{len(novos)} pares vistos só na receita", flush=True)


def completar_procedimentos(pasta: Path, usados: set, cad_res: list[dict]) -> None:
    """A despesa usa códigos que não estão no catálogo (ex.: -1, o "sem procedimento" do MV).
    Entram no catálogo como NAO CADASTRADO NA ORIGEM: o valor conta, nada é inventado."""
    arq = pasta / "procedimentos.csv"
    with open(arq, encoding="utf-8") as fh:
        cab = fh.readline().rstrip("\n").split(";")
        existentes = {l.split(";", 1)[0] for l in fh}
    novos = sorted({fmt(c) for c in usados if c is not None} - existentes - {""})
    if novos:
        with open(arq, "a", encoding="utf-8", newline="") as fh:
            for c in novos:
                v = dict.fromkeys(cab, "")
                v.update(cod_procedimento=c, descricao="NAO CADASTRADO NA ORIGEM", cod_especialidade="0")
                fh.write(";".join(v[k] for k in cab) + "\n")
    for r in cad_res:
        if r["arquivo"] == arq.name:
            r.update(linhas=r["linhas"] + len(novos), bytes=arq.stat().st_size, sha256=sha256(arq))
    print(f"[cadastros] procedimentos: +{len(novos)} códigos usados na despesa sem cadastro", flush=True)


def listar_faturas(conn: Conexao, comps: list[str], empresa: int) -> list[dict]:
    con = conn.abrir()
    cur = con.cursor()
    cur.execute(q.FATURAS, ano_de=comps[0][:4], ano_ate=comps[-1][:4], empresa=empresa)
    cols = [d[0].lower() for d in cur.description]
    alvo = set(comps)
    out = [d for d in (dict(zip(cols, r)) for r in cur) if d["competencia"] in alvo]
    con.close()
    return out


def bignumbers(ext: Extracao, comps: list[str]) -> list[dict]:
    """A tabela que o cliente confere contra os relatórios dele, uma linha por competência."""
    out = []
    for comp in comps:
        amb = ext.contas.get((comp, "AMB"), Totais())
        hos = ext.contas.get((comp, "HOS"), Totais())
        tot = Totais()
        tot.somar(amb)
        tot.somar(hos)
        ap_c = ext.contas_apr.get((comp, "conta"), Totais())
        ap_f = ext.contas_apr.get((comp, "fatura"), Totais())
        out.append({"competencia": comp,
                    "faturamento_emitido": ext.faturamento.get(comp, D0),
                    "receita_contraprestacao": ext.receita.get(comp, D0),
                    "contas_apresentado": tot.apresentado, "contas_pago": tot.pago,
                    "glosa": tot.glosa, "coparticipacao": tot.copart,
                    "amb_apresentado": amb.apresentado, "amb_pago": amb.pago,
                    "hos_apresentado": hos.apresentado, "hos_pago": hos.pago,
                    "linhas_contas": tot.n,
                    # mesma despesa pelo MÊS DE APRESENTAÇÃO da conta; *_pela_fatura = parte
                    # sem data na conta (MV vazio) que usou a apresentação da fatura
                    "apres_apresentado": ap_c.apresentado + ap_f.apresentado,
                    "apres_pago": ap_c.pago + ap_f.pago, "apres_glosa": ap_c.glosa + ap_f.glosa,
                    "apres_linhas": ap_c.n + ap_f.n,
                    "apres_apresentado_pela_fatura": ap_f.apresentado})
    return out


# --------------------------------------------------------------------------- S3
def enviar_s3(pasta: Path, tenant: str, execucao: str, s3env: dict[str, str]) -> int:
    import boto3  # só exigido com --s3

    sess = boto3.session.Session(
        aws_access_key_id=s3env.get("aws_access_key_id"),
        aws_secret_access_key=s3env.get("aws_secret_access_key"),
        region_name=s3env.get("region") or s3env.get("aws_region"))
    s3 = sess.client("s3", endpoint_url=s3env.get("endpoint_url") or None)
    bucket = s3env["bucket"]
    extra = {"ServerSideEncryption": "aws:kms", "SSEKMSKeyId": s3env["kms_key_id"]} \
        if s3env.get("kms_key_id") else {"ServerSideEncryption": "AES256"}
    prefixo = f"tenant/{tenant}/landing/mv_dbaps/{execucao}/"
    n = 0
    for arq in sorted(pasta.rglob("*")):
        if arq.is_file():
            s3.upload_file(str(arq), bucket, prefixo + arq.relative_to(pasta).as_posix(), ExtraArgs=extra)
            n += 1
    print(f"[s3] {n} arquivos em s3://{bucket}/{prefixo}", flush=True)
    return n


# --------------------------------------------------------------------------- main
def competencias(de: str, ate: str) -> list[str]:
    a, m = int(de[:4]), int(de[5:])
    fim = (int(ate[:4]), int(ate[5:]))
    out = []
    while (a, m) <= fim:
        out.append(f"{a:04d}-{m:02d}")
        m += 1
        if m > 12:
            a, m = a + 1, 1
    return out


def ultimos_meses(n: int) -> tuple[str, str]:
    hoje = datetime.now()
    a, m = hoje.year, hoje.month
    ate = f"{a:04d}-{m:02d}"
    for _ in range(n - 1):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
    return f"{a:04d}-{m:02d}", ate


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tenant", help="código do tenant (padrão: ans-<registro ANS da operadora>)")
    ap.add_argument("--empresa", type=int, help="CD_MULTI_EMPRESA (obrigatório se a base tiver mais de uma operadora)")
    ap.add_argument("--de", help="AAAA-MM (competência da fatura)")
    ap.add_argument("--ate", help="AAAA-MM")
    ap.add_argument("--meses", type=int, help="alternativa a --de/--ate: os N últimos meses")
    ap.add_argument("--conexoes", type=int, default=4, help="workers/conexões simultâneas (padrão 4)")
    ap.add_argument("--saida", default="extracoes", help="pasta local de saída")
    ap.add_argument("--env", default="mv.env", help="credenciais da base (fora do git)")
    ap.add_argument("--s3", action="store_true", help="enviar ao S3 ao final")
    ap.add_argument("--s3-env", default="s3.env", help="credenciais do S3 (fora do git)")
    ap.add_argument("--sal", default=None, help="arquivo do sal (padrão ~/.w2health/<tenant>.sal)")
    ap.add_argument("--sem-cadastros", action="store_true")
    a = ap.parse_args(argv)
    if a.meses:
        a.de, a.ate = ultimos_meses(a.meses)
    if not (a.de and a.ate):
        ap.error("informe --de e --ate, ou --meses")

    conn = Conexao(ler_env(Path(a.env)))
    operadora = identificar_operadora(conn, a.empresa)
    a.tenant = a.tenant or f"ans-{operadora['registro_ans']}"
    print(f"[operadora] {operadora['nome']} (ANS {operadora['registro_ans']}) -> tenant {a.tenant}", flush=True)
    execucao = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    pasta = Path(a.saida) / a.tenant / "mv_dbaps" / execucao
    pasta.mkdir(parents=True, exist_ok=True)
    pseud = Pseudonimo(Path(a.sal) if a.sal else Path.home() / ".w2health" / f"{a.tenant}.sal")
    t0 = time.time()
    comps = competencias(a.de, a.ate)
    faturas = listar_faturas(conn, comps, operadora["cd_multi_empresa"])
    print(f"[faturas] {len(faturas)} faturas em {len(comps)} competências", flush=True)

    ext = Extracao(conn, pasta, pseud, operadora["cd_multi_empresa"])
    cad_res: list = []

    def cadastros():
        cad_res.extend(extrair_cadastros(conn, pasta / "cadastros", pseud))

    # cadastros e receita primeiro (curtos); depois as faturas
    tarefas = ([] if a.sem_cadastros else [cadastros])
    tarefas += [lambda c=c: ext.receita_comp(c) for c in comps]
    tarefas += [lambda c=c: ext.faturamento_comp(c) for c in comps]
    tarefas += [lambda f=f, o=o: ext.eventos(o, f) for f in faturas for o in ("AMB", "HOS")]
    try:
        with ThreadPoolExecutor(max_workers=max(1, a.conexoes)) as ex:
            for fut in [ex.submit(t) for t in tarefas]:
                fut.result()  # propaga o primeiro erro
    finally:
        ext.fechar_conexoes()

    if cad_res:
        completar_plano_contratos(pasta / "cadastros", ext.pares_receita, cad_res)
        completar_procedimentos(pasta / "cadastros", ext.procs_eventos, cad_res)
    arquivos = {nome: r.fechar() for nome, r in
                (("eventos", ext.calc), ("eventos_fora_calculo", ext.fora),
                 ("receitas_reconhecidas", ext.rec), ("faturas", ext.fat))}
    big = bignumbers(ext, comps)
    (pasta / "operadora.json").write_text(json.dumps(operadora, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {"versao": VERSAO, "tenant": a.tenant, "execucao": execucao, "de": a.de, "ate": a.ate,
                "operadora": operadora, "concluida": True,
                "pseudonimizacao": "HMAC-SHA256(sal local)[:16]", "competencia": "FATURA.NR_ANO/NR_MES",
                "faturas": len(faturas), "cadastros": cad_res or None,
                "competencias": [{"competencia": c,
                                  "bignumbers": {k: str(v) for k, v in b.items() if k != "competencia"},
                                  "arquivos": [{"entidade": nome, **arqs[c]}
                                               for nome, arqs in arquivos.items() if c in arqs]}
                                 for c, b in zip(comps, big)]}
    with open(pasta / "bignumbers.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(list(big[0].keys()))
        w.writerows([fmt(v.quantize(CENTAVO) if isinstance(v, Decimal) else v) for v in b.values()]
                    for b in big)  # o relatório do cliente é em centavos
    manifest["segundos"] = round(time.time() - t0, 1)
    # manifest.json por ÚLTIMO: é o sinal de pacote completo para a plataforma detectar a carga
    (pasta / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.s3:
        enviar_s3(pasta, a.tenant, execucao, ler_env(Path(a.s3_env)))
    print(f"[fim] {ext.linhas:,} linhas de fatos, {pasta} em {manifest['segundos']}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
