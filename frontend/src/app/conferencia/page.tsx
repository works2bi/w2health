"use client";

import { useState } from "react";

import { Button, Card, DataState, PageHeader, Select, Stat, Table, Td, Th } from "@/components/ui";
import { fmtBRL, fmtBRLCompact, fmtCompetencia, fmtCompetenciaCurta, fmtNum, fmtPct } from "@/lib/format";
import { useApi } from "@/lib/useApi";

/**
 * Big numbers por competência: os números que a operadora confere contra os relatórios
 * dela antes de qualquer análise (faturamento, contas médicas, glosa). Valores em centavos
 * na tabela: a conferência é ao centavo.
 */
interface Linha {
  competencia: string;
  faturamento_emitido: number;
  titulos_emitidos: number;
  faturamento_cancelado: number;
  titulos_cancelados: number;
  receita_contraprestacao: number;
  contas_apresentado: number;
  glosa: number;
  contas_pago: number;
  coparticipacao: number;
  despesa_liquida: number;
  sinistralidade: number | null;
  receita_status: string | null;
  beneficiarios_ativos: number | null;
  eventos: number | null;
}

const COLUNAS: { chave: keyof Linha; rotulo: string; dica?: string }[] = [
  { chave: "faturamento_emitido", rotulo: "Faturamento emitido", dica: "Σ títulos emitidos (cancelados fora)" },
  { chave: "receita_contraprestacao", rotulo: "Contraprestação", dica: "receita reconhecida: base da sinistralidade" },
  { chave: "contas_apresentado", rotulo: "Contas apresentadas" },
  { chave: "glosa", rotulo: "Glosa" },
  { chave: "contas_pago", rotulo: "Contas pagas", dica: "apresentado − glosa" },
  { chave: "coparticipacao", rotulo: "Coparticipação" },
  { chave: "despesa_liquida", rotulo: "Despesa líquida", dica: "pago − coparticipação" },
];

function exportarCsv(linhas: Linha[]) {
  const cab = ["competencia", ...COLUNAS.map((c) => c.chave), "sinistralidade", "titulos_emitidos",
    "faturamento_cancelado", "titulos_cancelados", "beneficiarios_ativos", "eventos"];
  const corpo = linhas.map((l) => cab.map((k) => {
    const v = l[k as keyof Linha];
    return v == null ? "" : typeof v === "number" ? String(v).replace(".", ",") : v;
  }).join(";"));
  const blob = new Blob(["\ufeff" + [cab.join(";"), ...corpo].join("\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "bignumbers.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}

export default function ConferenciaPage() {
  const res = useApi<{ competencias: Linha[] }>("/analytics/sinistralidade/bignumbers");
  const linhas = res.data?.competencias ?? [];
  const [escolhida, setSel] = useState<string | null>(null);
  const sel = escolhida ?? linhas[linhas.length - 1]?.competencia ?? null; // padrão: a mais recente
  const atual = linhas.find((l) => l.competencia === sel);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Big Numbers"
        description="Os números que a operadora confere contra os próprios relatórios, por competência. Se faturamento, contas médicas e glosa não baterem, nenhuma análise vale: corrija a carga antes."
        actions={
          <>
            <Select value={sel ?? ""} onChange={(e) => setSel(e.target.value)} aria-label="Competência">
              {[...linhas].reverse().map((l) => (
                <option key={l.competencia} value={l.competencia}>{fmtCompetencia(l.competencia)}</option>
              ))}
            </Select>
            <Button onClick={() => exportarCsv(linhas)} disabled={!linhas.length}>Exportar CSV</Button>
          </>
        }
      />

      <DataState isLoading={res.isLoading} error={res.error} empty={!linhas.length}>
        {atual && (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Stat label="Faturamento emitido" value={fmtBRLCompact(atual.faturamento_emitido)}
                  hint={`${fmtNum(atual.titulos_emitidos)} títulos${atual.titulos_cancelados ? ` · ${fmtNum(atual.titulos_cancelados)} cancelados` : ""}`} />
            <Stat label="Contraprestação" value={fmtBRLCompact(atual.receita_contraprestacao)}
                  hint={atual.beneficiarios_ativos ? `${fmtNum(atual.beneficiarios_ativos)} vidas` : undefined} />
            <Stat label="Contas apresentadas" value={fmtBRLCompact(atual.contas_apresentado)}
                  hint={atual.eventos ? `${fmtNum(atual.eventos)} eventos` : undefined} />
            <Stat label="Glosa" value={fmtBRLCompact(atual.glosa)}
                  hint={atual.contas_apresentado ? `${fmtPct((100 * atual.glosa) / atual.contas_apresentado)} do apresentado` : undefined} />
            <Stat label="Contas pagas" value={fmtBRLCompact(atual.contas_pago)}
                  hint={`copart ${fmtBRLCompact(atual.coparticipacao)}`} />
            <Stat label="Sinistralidade" value={fmtPct(atual.sinistralidade)}
                  hint={atual.receita_status === "divergente" ? "receita divergente: não publicada" : "despesa líquida ÷ contraprestação"} />
          </div>
        )}

        <Card title="Conferência por competência (centavos)">
          <Table>
            <thead>
              <tr>
                <Th>Competência</Th>
                {COLUNAS.map((c) => (
                  <Th key={c.chave} className="text-right"><span title={c.dica}>{c.rotulo}</span></Th>
                ))}
                <Th className="text-right">Sinistralidade</Th>
              </tr>
            </thead>
            <tbody>
              {[...linhas].reverse().map((l) => (
                <tr key={l.competencia} className={l.competencia === sel ? "bg-brand-50" : ""}
                    onClick={() => setSel(l.competencia)} style={{ cursor: "pointer" }}>
                  <Td>{fmtCompetenciaCurta(l.competencia)}</Td>
                  {COLUNAS.map((c) => (
                    <Td key={c.chave} className="text-right tabular-nums">{fmtBRL(l[c.chave] as number, true)}</Td>
                  ))}
                  <Td className="text-right tabular-nums">{fmtPct(l.sinistralidade)}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      </DataState>
    </div>
  );
}
