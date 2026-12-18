import os, sys, oracledb
# modo thick (senha com verificador 10G): caminho do Instant Client em ORACLE_INSTANT_CLIENT
oracledb.init_oracle_client(lib_dir=os.environ["ORACLE_INSTANT_CLIENT"])
def cfg(path):
    d = {}
    for line in open(path, encoding="utf-8"):
        if ":" in line:
            k, v = line.split(":", 1); d[k.strip().lower()] = v.strip()
    return d
def connect(path):
    c = cfg(path)
    dsn = oracledb.makedsn(c["host"], int(c["porta"]), service_name=c["database/service name"])
    con = oracledb.connect(user=c["user"], password=c["password"], dsn=dsn, tcp_connect_timeout=15)
    cur = con.cursor()
    cur.execute("SET TRANSACTION READ ONLY")  # nada de escrita nesta sessão
    return con, cur
if __name__ == "__main__":
    con, cur = connect(sys.argv[1])
    cur.execute("select banner from v$version where rownum = 1")
    print("versao:", cur.fetchone()[0])
    cur.execute("select user, sys_context('USERENV','DB_NAME') from dual"); print("usuario/db:", cur.fetchone())
    cur.execute("select privilege from session_privs order by 1"); print("privilegios de sistema:", [r[0] for r in cur])
    cur.execute("select granted_role from user_role_privs"); print("roles:", [r[0] for r in cur])
    cur.execute("select count(*) from user_tables"); print("tabelas no schema:", cur.fetchone()[0])
