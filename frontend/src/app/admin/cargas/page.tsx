"use client";

/**
 * Admin Works2Data — Cargas da landing.
 *
 * O extrator (ex.: MV / DBAPS) deixa um pacote por operadora na landing. Aqui a carga nova é
 * identificada pela operadora (registro ANS, único) e convertida em tenant: cria o tenant, a
 * fonte de dados e enfileira cadastros + uma competência por vez no pipeline.
 */

import { useState } from "react";

import { Button, Card, DataState, Dialog, Field, Input, PageHeader, StatusBadge, Table, Td, Th } from "@/components/ui";
import { apiSend, ApiError } from "@/lib/api";
import { fmtBRL, fmtBRLCompact, fmtCompetenciaCurta, fmtNum } from "@/lib/format";
import { useApi } from "@/lib/useApi";

interface Operadora {
  nome: string | null;
  razao_social: string | null;
  cnpj: string | null;
  registro_ans: string | null;
  uf: string | null;
  porte: string | null;
  tipo_operadora: string | null;
}
interface Pacote {
  id: string;
  fonte: string;
  execucao: string;
  versao_extrator: string | null;
  operadora: Operadora;
  tenant_sugerido: string | null;
  de: string | null;
  ate: string | null;
  competencias: number;
  totais: Record<string, number>;
  tenant: { id: string; name: string } | null;
  status: "NOVA" | "TENANT_SEM_CARGA" | "CARREGANDO" | "COM_FALHA" | "CARREGADA";
  jobs: Record<string, number>;
}
interface Ingestao {
  id: number;
  status: string;
  stage: string | null;
  job: string | null;
  erro: string | null;
  falha: unknown;
  recebidas: number | null;
  validas: number | null;
  rejeitadas: number | null;
  competencia_inicio: string | null;
  competencia_fim: string | null;
}
interface Detalhe extends Pacote {
  bignumbers: Record<string, string>[];
  ingestoes: Ingestao[];
}

const SITUACAO: Record<Pacote["status"], { rotulo: string; tom: "info" | "warning" | "success" | "danger" | "neutral" }> = {
  NOVA: { rotulo: "Nova carga", tom: "info" },
  TENANT_SEM_CARGA: { rotulo: "Tenant sem carga", tom: "warning" },
  CARREGANDO: { rotulo: "Carregando", tom: "warning" },
  COM_FALHA: { rotulo: "Com falha", tom: "danger" },
  CARREGADA: { rotulo: "Carregada", tom: "success" },
};

const fmtCnpj = (c: string | null) =>
  c && c.length === 14 ? `${c.slice(0, 2)}.${c.slice(2, 5)}.${c.slice(5, 8)}/${c.slice(8, 12)}-${c.slice(12)}` : c ?? "—";
const fmtExecucao = (e: string) => `${e.slice(6, 8)}/${e.slice(4, 6)}/${e.slice(0, 4)} ${e.slice(9, 11)}:${e.slice(11, 13)} UTC`;
const num = (v: string | undefined) => (v == null || v === "" ? null : Number(v));

export default function CargasPage() {
  const lista = useApi<{ landing_configurada: boolean; itens: Pacote[] }>("/admin/cargas", {
    refreshInterval: (d) => (d?.itens.some((p) => p.status === "CARREGANDO") ? 5000 : 0),
  });
  const [aberto, setAberto] = useState<string | null>(null);
  const [converter, setConverter] = useState<Pacote | null>(null);
  const itens = lista.data?.itens ?? [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Cargas"
        description="Pacotes que os extratores deixaram na landing, identificados pela operadora (registro ANS). Uma carga nova vira tenant: o tenant é criado e as cargas entram na fila (cadastros e depois uma competência por vez)."
      />
      <DataState isLoading={lista.isLoading} error={lista.error}>
        {lista.data && !lista.data.landing_configurada && (
          <Card><p className="text-sm text-slate-600">Landing não configurada neste ambiente (LANDING_DIR).</p></Card>
        )}
        {lista.data?.landing_configurada && itens.length === 0 && (
          <Card><p className="text-sm text-slate-600">Nenhum pacote completo na landing. Rode o extrator e aguarde o <code>manifest.json</code>.</p></Card>
        )}
        {itens.map((p) => (
          <Card
            key={p.id}
            title={
              <span className="flex flex-wrap items-center gap-2">
                {p.operadora.nome ?? p.tenant_sugerido}
                <StatusBadge tone={SITUACAO[p.status].tom}>{SITUACAO[p.status].rotulo}</StatusBadge>
              </span>
            }
            action={
              <div className="flex gap-2">
                <Button size="sm" onClick={() => setAberto(aberto === p.id ? null : p.id)}>
                  {aberto === p.id ? "Fechar" : "Detalhes"}
                </Button>
                {p.status === "NOVA" && (
                  <Button size="sm" variant="primary" onClick={() => setConverter(p)}>Converter em tenant</Button>
                )}
              </div>
            }
          >
            <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm md:grid-cols-4">
              <Info rotulo="Registro ANS" valor={p.operadora.registro_ans} />
              <Info rotulo="CNPJ" valor={fmtCnpj(p.operadora.cnpj)} />
              <Info rotulo="Razão social" valor={p.operadora.razao_social} />
              <Info rotulo="UF / porte" valor={[p.operadora.uf, p.operadora.porte].filter(Boolean).join(" / ") || "—"} />
              <Info rotulo="Fonte" valor={`${p.fonte} (${p.versao_extrator ?? "?"})`} />
              <Info rotulo="Extraído em" valor={fmtExecucao(p.execucao)} />
              <Info rotulo="Período" valor={p.de && p.ate ? `${fmtCompetenciaCurta(`${p.de}-01`)} a ${fmtCompetenciaCurta(`${p.ate}-01`)} (${p.competencias} meses)` : "—"} />
              <Info rotulo="Tenant" valor={p.tenant ? `${p.tenant.name} (${p.tenant.id})` : `— (sugerido: ${p.tenant_sugerido})`} />
              <Info rotulo="Faturamento emitido" valor={fmtBRLCompact(p.totais.faturamento_emitido)} />
              <Info rotulo="Contas apresentadas" valor={fmtBRLCompact(p.totais.contas_apresentado)} />
              <Info rotulo="Glosa" valor={fmtBRLCompact(p.totais.glosa)} />
              <Info rotulo="Linhas de contas" valor={fmtNum(p.totais.linhas_contas)} />
            </div>
            {Object.keys(p.jobs).length > 0 && (
              <p className="mt-3 text-xs text-slate-500">
                Fila: {Object.entries(p.jobs).map(([k, v]) => `${k} ${v}`).join(" · ")}
              </p>
            )}
            {aberto === p.id && <DetalhePacote id={p.id} carregando={p.status === "CARREGANDO"} />}
          </Card>
        ))}
      </DataState>

      {converter && (
        <ConverterDialog pacote={converter} onClose={() => setConverter(null)} onDone={() => { setConverter(null); lista.reload(); }} />
      )}
    </div>
  );
}

function Info({ rotulo, valor }: { rotulo: string; valor: string | null | undefined }) {
  return (
    <div>
      <div className="text-xs uppercase tracking-wide text-slate-400">{rotulo}</div>
      <div className="text-slate-800">{valor ?? "—"}</div>
    </div>
  );
}

function DetalhePacote({ id, carregando }: { id: string; carregando: boolean }) {
  const d = useApi<Detalhe>(`/admin/cargas/${encodeURIComponent(id)}`, { refreshInterval: carregando ? 5000 : 0 });
  return (
    <div className="mt-4 space-y-4">
      <DataState isLoading={d.isLoading} error={d.error}>
        {d.data && d.data.ingestoes.length > 0 && (
          <div>
            <h3 className="mb-2 text-sm font-semibold text-slate-800">Andamento das cargas</h3>
            <Table>
              <thead><tr><Th>#</Th><Th>Competências</Th><Th>Etapa</Th><Th>Fila</Th><Th className="text-right">Recebidas</Th><Th className="text-right">Válidas</Th><Th className="text-right">Rejeitadas</Th><Th>Falha</Th></tr></thead>
              <tbody>
                {d.data.ingestoes.map((r) => (
                  <tr key={r.id}>
                    <Td>{r.id}</Td>
                    <Td>{r.competencia_inicio ? `${fmtCompetenciaCurta(r.competencia_inicio)}${r.competencia_fim && r.competencia_fim !== r.competencia_inicio ? ` a ${fmtCompetenciaCurta(r.competencia_fim)}` : ""}` : "cadastros"}</Td>
                    <Td>{r.stage ?? r.status}</Td>
                    <Td>{r.job ?? "—"}</Td>
                    <Td className="text-right tabular-nums">{fmtNum(r.recebidas)}</Td>
                    <Td className="text-right tabular-nums">{fmtNum(r.validas)}</Td>
                    <Td className="text-right tabular-nums">{fmtNum(r.rejeitadas)}</Td>
                    <Td className="max-w-md text-xs text-rose-700">{r.erro ?? (r.falha ? String(r.falha) : "")}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
        {d.data && (
          <div>
            <h3 className="mb-2 text-sm font-semibold text-slate-800">Big numbers da extração (para conferir com a operadora)</h3>
            <Table>
              <thead><tr><Th>Competência</Th><Th className="text-right">Faturamento</Th><Th className="text-right">Contraprestação</Th><Th className="text-right">Apresentado</Th><Th className="text-right">Pago</Th><Th className="text-right">Glosa</Th><Th className="text-right">Linhas</Th></tr></thead>
              <tbody>
                {[...d.data.bignumbers].reverse().map((b) => (
                  <tr key={b.competencia}>
                    <Td>{fmtCompetenciaCurta(`${b.competencia}-01`)}</Td>
                    <Td className="text-right tabular-nums">{fmtBRL(num(b.faturamento_emitido), true)}</Td>
                    <Td className="text-right tabular-nums">{fmtBRL(num(b.receita_contraprestacao), true)}</Td>
                    <Td className="text-right tabular-nums">{fmtBRL(num(b.contas_apresentado), true)}</Td>
                    <Td className="text-right tabular-nums">{fmtBRL(num(b.contas_pago), true)}</Td>
                    <Td className="text-right tabular-nums">{fmtBRL(num(b.glosa), true)}</Td>
                    <Td className="text-right tabular-nums">{fmtNum(num(b.linhas_contas))}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
      </DataState>
    </div>
  );
}

function ConverterDialog({ pacote, onClose, onDone }: { pacote: Pacote; onClose: () => void; onDone: () => void }) {
  const [code, setCode] = useState(pacote.tenant_sugerido ?? "");
  const [name, setName] = useState(pacote.operadora.nome ?? "");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const enviar = async () => {
    setEnviando(true);
    setErro(null);
    try {
      await apiSend(`/admin/cargas/${encodeURIComponent(pacote.id)}/tenant`, "POST", { code, name, plan_code: "ENTERPRISE" });
      onDone();
    } catch (e) {
      setErro(e instanceof ApiError ? e.message : "Falha ao converter.");
    } finally {
      setEnviando(false);
    }
  };
  return (
    <Dialog open title="Converter carga em tenant" onClose={onClose}>
      <div className="space-y-3 text-sm">
        <p className="text-slate-600">
          Cria o tenant da operadora <strong>{pacote.operadora.razao_social ?? pacote.operadora.nome}</strong> (ANS {pacote.operadora.registro_ans}),
          a fonte <code>{pacote.fonte}</code> e enfileira {pacote.competencias + 1} cargas: cadastros e uma por competência. O worker processa em ordem.
        </p>
        <Field label="Código do tenant">{(id) => <Input id={id} value={code} onChange={(e) => setCode(e.target.value)} />}</Field>
        <Field label="Nome exibido">{(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        {erro && <p className="text-rose-700">{erro}</p>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancelar</Button>
          <Button variant="primary" loading={enviando} onClick={enviar}>Converter</Button>
        </div>
      </div>
    </Dialog>
  );
}
