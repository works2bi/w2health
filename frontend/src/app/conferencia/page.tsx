"use client";

import { useState } from "react";

import { Button, Card, DataState, PageHeader, Select, Stat, Table, Td, Th } from "@/components/ui";
import { fmtBRL, fmtBRLCompact, fmtCompetencia, fmtCompetenciaCurta, fmtNum, fmtPct } from "@/lib/format";
import { useApi } from "@/lib/useApi";

/**
 * Big numbers por competência: os números que a operadora confere contra os relatórios
 * dela antes de qualquer análise (faturamento, contas médicas, glosa). Valores em centavos
 * na tabela: a conferência é ao centavo.
 *
 * Contas médicas sempre em DUAS bases de mês, lado a lado: pela competência da FATURA do
 * prestador (base da sinistralidade) e pelo mês de APRESENTAÇÃO da conta. Relatórios do ERP
 * usam uma ou outra; com as duas na tela, a conferência não depende de adivinhar o critério.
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
  apres_apresentado: number | null;
  apres_glosa: number | null;
  apres_pago: number | null;
  apres_eventos: number | null;
  coparticipacao: number;
  despesa_liquida: number;
  sinistralidade: number | null;
  receita_status: string | null;
  beneficiarios_ativos: number | null;
  eventos: number | null;
}

type Col = { chave: keyof Linha; rotulo: string; dica?: string };

const RECEITA: Col[] = [
  { chave: "faturamento_emitido", rotulo: "Faturamento emitido", dica: "Σ títulos emitidos (cancelados fora)" },
  { chave: "receita_contraprestacao", rotulo: "Contraprestação", dica: "receita reconhecida: base da sinistralidade" },
];
const POR_FATURA: Col[] = [
  { chave: "contas_apresentado", rotulo: "Apresentado" },
  { chave: "glosa", rotulo: "Glosa" },
  { chave: "contas_pago", rotulo: "Pago", dica: "apresentado − glosa" },
];
const POR_APRESENTACAO: Col[] = [
  { chave: "apres_apresentado", rotulo: "Apresentado" },
  { chave: "apres_glosa", rotulo: "Glosa" },
  { chave: "apres_pago", rotulo: "Pago", dica: "apresentado − glosa" },
];
const RESULTADO: Col[] = [
  { chave: "coparticipacao", rotulo: "Coparticipação" },
  { chave: "despesa_liquida", rotulo: "Despesa líquida", dica: "pago − coparticipação" },
];
const COLUNAS = [...RECEITA, ...POR_FATURA, ...POR_APRESENTACAO, ...RESULTADO];

function exportarCsv(linhas: Linha[]) {
  const nome = (c: Col) =>
    POR_FATURA.includes(c) ? `fatura_${c.chave}` : POR_APRESENTACAO.includes(c) ? `apresentacao_${c.chave.replace("apres_", "")}` : c.chave;
  const cab = ["competencia", ...COLUNAS.map(nome), "sinistralidade", "titulos_emitidos",
    "faturamento_cancelado", "titulos_cancelados", "beneficiarios_ativos", "eventos", "apres_eventos"];
  const chaves = ["competencia", ...COLUNAS.map((c) => c.chave), "sinistralidade", "titulos_emitidos",
    "faturamento_cancelado", "titulos_cancelados", "beneficiarios_ativos", "eventos", "apres_eventos"];
  const corpo = linhas.map((l) => chaves.map((k) => {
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

const pctGlosa = (glosa: number | null, apres: number | null) =>
  apres ? `${fmtPct((100 * (glosa ?? 0)) / apres)} do apresentado` : undefined;

function BlocoContas({ titulo, dica, apresentado, glosa, pago, eventos }: {
  titulo: string; dica: string; apresentado: number | null; glosa: number | null;
  pago: number | null; eventos: number | null;
}) {
  return (
    <Card title={titulo}>
      <p className="mb-3 text-xs text-slate-500">{dica}</p>
      {apresentado == null ? (
        <p className="text-sm text-slate-500">Sem contas com essa data neste mês.</p>
      ) : (
        <div className="grid grid-cols-3 gap-3">
          <Stat label="Apresentado" value={fmtBRLCompact(apresentado)}
                hint={eventos ? `${fmtNum(eventos)} eventos` : undefined} />
          <Stat label="Glosa" value={fmtBRLCompact(glosa)} hint={pctGlosa(glosa, apresentado)} />
          <Stat label="Pago" value={fmtBRLCompact(pago)} />
        </div>
      )}
    </Card>
  );
}

export default function ConferenciaPage() {
  const res = useApi<{ competencias: Linha[] }>("/analytics/sinistralidade/bignumbers");
  const linhas = res.data?.competencias ?? [];
  const [escolhida, setSel] = useState<string | null>(null);
  const sel = escolhida ?? linhas[linhas.length - 1]?.competencia ?? null; // padrão: a mais recente
  const atual = linhas.find((l) => l.competencia === sel);
  const valor = (l: Linha, c: Col) => {
    const v = l[c.chave] as number | null;
    return v == null ? "—" : fmtBRL(v, true);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Big Numbers"
        description="Os números que a operadora confere contra os próprios relatórios, por competência. Contas médicas aparecem pelas duas datas que os relatórios do ERP usam: competência da fatura do prestador e mês de apresentação da conta."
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
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label="Faturamento emitido" value={fmtBRLCompact(atual.faturamento_emitido)}
                    hint={`${fmtNum(atual.titulos_emitidos)} títulos${atual.titulos_cancelados ? ` · ${fmtNum(atual.titulos_cancelados)} cancelados` : ""}`} />
              <Stat label="Contraprestação" value={fmtBRLCompact(atual.receita_contraprestacao)}
                    hint={atual.beneficiarios_ativos ? `${fmtNum(atual.beneficiarios_ativos)} vidas` : undefined} />
              <Stat label="Coparticipação" value={fmtBRLCompact(atual.coparticipacao)}
                    hint={`despesa líquida ${fmtBRLCompact(atual.despesa_liquida)}`} />
              <Stat label="Sinistralidade" value={fmtPct(atual.sinistralidade)}
                    hint={atual.receita_status === "divergente" ? "receita divergente: não publicada" : "despesa líquida ÷ contraprestação (base fatura)"} />
            </div>
            <div className="grid gap-3 lg:grid-cols-2">
              <BlocoContas titulo="Contas médicas · por competência da fatura"
                           dica="Mês da fatura do prestador. É a base da sinistralidade e das demais telas."
                           apresentado={atual.contas_apresentado} glosa={atual.glosa}
                           pago={atual.contas_pago} eventos={atual.eventos} />
              <BlocoContas titulo="Contas médicas · por mês de apresentação"
                           dica="Data de apresentação da conta. Quando o ERP não traz essa data, vale a da fatura."
                           apresentado={atual.apres_apresentado} glosa={atual.apres_glosa}
                           pago={atual.apres_pago} eventos={atual.apres_eventos} />
            </div>
          </>
        )}

        <Card title="Conferência por competência (centavos)">
          <Table>
            <thead>
              <tr>
                <Th />
                <Th colSpan={RECEITA.length} />
                <Th colSpan={POR_FATURA.length} className="text-center">Contas · por fatura</Th>
                <Th colSpan={POR_APRESENTACAO.length} className="text-center">Contas · por apresentação</Th>
                <Th colSpan={RESULTADO.length + 1} />
              </tr>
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
                    <Td key={c.chave} className="text-right tabular-nums">{valor(l, c)}</Td>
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
