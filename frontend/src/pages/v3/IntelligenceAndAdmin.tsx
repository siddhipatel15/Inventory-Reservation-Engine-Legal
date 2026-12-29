import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest, downloadCsv } from "../../api/client";
import { StatusBadge } from "../../components/ui/StatusBadge";
import type { InventoryItem, PaginatedData } from "../../types/api";

export function BarcodeScannerPage() {
  const { t } = useTranslation();
  const [code, setCode] = useState("LEG-001");
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const lookup = async () => {
    setErr(null);
    setResult(null);
    try {
      const res = await apiRequest<Record<string, unknown>>(`/barcodes/lookup/${encodeURIComponent(code.trim())}`);
      setResult(res.data);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.barcodes")}</h1>
      <div className="card-surface flex flex-wrap gap-2 p-4">
        <input value={code} onChange={(e) => setCode(e.target.value)} placeholder={t("v3.lookup")} className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm font-mono" />
        <button onClick={() => void lookup()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white">{t("v3.lookup")}</button>
        <button onClick={() => void downloadCsv(`/barcodes/label/${encodeURIComponent(code.trim())}`, `label-${code}.pdf`)} className="rounded-lg border border-border px-3 py-2 text-xs">{t("v3.downloadPdf")}</button>
      </div>
      {err && <p className="text-xs text-danger">{err}</p>}
      {result && (
        <div className="card-surface p-4 text-sm">
          <pre className="overflow-x-auto text-xs">{JSON.stringify(result, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}

export function AiForecastingPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [productId, setProductId] = useState("");
  const { data: products } = useQuery({ queryKey: ["inventory", "select"], queryFn: () => apiRequest<PaginatedData<InventoryItem>>("/inventory?page=1&page_size=100") });
  const { data: runs } = useQuery({
    queryKey: ["forecasts"],
    queryFn: () =>
      apiRequest<Array<{ id: string; model_name: string; data_points: number; is_insufficient_data: boolean; mae: string | null; rmse: string | null; wape: string | null }>>("/forecasting"),
  });
  const runForecast = useMutation({
    mutationFn: () => apiRequest(`/forecasting/run/${productId}`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["forecasts"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.forecasting")}</h1>
      <div className="card-surface flex gap-2 p-4">
        <select value={productId} onChange={(e) => setProductId(e.target.value)} className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <option value="">{t("reservations.product")}</option>
          {products?.data.items.map((p) => <option key={p.id} value={p.id}>{p.sku} — {p.name}</option>)}
        </select>
        <button disabled={!productId || runForecast.isPending} onClick={() => runForecast.mutate()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50">{t("v3.runForecast")}</button>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">Model</th>
              <th className="px-4 py-3">Points</th>
              <th className="px-4 py-3">MAE</th>
              <th className="px-4 py-3">RMSE</th>
              <th className="px-4 py-3">WAPE</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {runs?.data.map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-3 text-xs font-medium">
                  {r.model_name}{" "}
                  {r.is_insufficient_data && <span className="ml-2 text-warning">({t("v3.insufficientData")})</span>}
                </td>
                <td className="px-4 py-3 text-xs">{r.data_points}</td>
                <td className="px-4 py-3 text-xs">{r.mae ?? "—"}</td>
                <td className="px-4 py-3 text-xs">{r.rmse ?? "—"}</td>
                <td className="px-4 py-3 text-xs">{r.wape ? `${r.wape}%` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function SmartReorderPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["reorder"],
    queryFn: () =>
      apiRequest<Array<{ id: string; inventory_position: number; reorder_point: number; recommended_quantity: number; urgency: string; status: string; explanation: string }>>("/reorder"),
  });
  const generate = useMutation({
    mutationFn: () => apiRequest("/reorder/generate", { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["reorder"] }),
  });
  const dismiss = useMutation({
    mutationFn: (id: string) => apiRequest(`/reorder/${id}/dismiss`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["reorder"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{t("v3.reorder")}</h1>
        <button onClick={() => generate.mutate()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white">{t("v3.generateReorder")}</button>
      </div>
      <div className="space-y-2">
        {data?.data.map((r) => (
          <div key={r.id} className="card-surface flex items-center justify-between gap-4 p-4">
            <div>
              <p className="text-sm font-medium">{r.urgency} · Recommended: {r.recommended_quantity}</p>
              <p className="text-xs text-text-secondary">{r.explanation}</p>
            </div>
            {r.status === "OPEN" && (
              <button onClick={() => dismiss.mutate(r.id)} className="rounded border border-border px-2.5 py-1 text-xs">{t("v3.dismiss")}</button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function AiAssistantPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [prompt, setPrompt] = useState("");
  const { data: history } = useQuery({
    queryKey: ["aiHistory"],
    queryFn: () =>
      apiRequest<Array<{ id: string; role: string; content: string; provider: string }>>("/ai/assistant/history"),
  });
  const ask = useMutation({
    mutationFn: () => apiRequest("/ai/assistant/ask", { method: "POST", body: { prompt } }),
    onSuccess: () => {
      setPrompt("");
      void qc.invalidateQueries({ queryKey: ["aiHistory"] });
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <h1 className="text-xl font-semibold">{t("v3.assistant")}</h1>
        <span className="rounded-full border border-border bg-surface-muted px-2.5 py-0.5 text-[11px]">{t("v3.advisoryBadge")}</span>
      </div>
      <div className="card-surface max-h-96 space-y-2 overflow-y-auto p-4">
        {history?.data.map((m) => (
          <div key={m.id} className={`rounded-lg p-3 text-sm ${m.role === "user" ? "bg-primary/10" : "bg-surface-muted"}`}>
            <p className="whitespace-pre-wrap">{m.content}</p>
            <p className="mt-1 text-[10px] text-text-secondary">{m.provider}</p>
          </div>
        ))}
      </div>
      <div className="flex gap-2">
        <input value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder={t("v3.askPlaceholder")} className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
        <button disabled={!prompt.trim() || ask.isPending} onClick={() => ask.mutate()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50">{t("v3.send")}</button>
      </div>
    </div>
  );
}

export function ReportsPage() {
  const { t } = useTranslation();
  const reportTypes = ["inventory", "low-stock", "reservations", "purchase-orders", "transfers", "reorder", "audit"];
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.reports")}</h1>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {reportTypes.map((rt) => (
          <div key={rt} className="card-surface space-y-3 p-4">
            <p className="font-semibold capitalize">{rt.replace("-", " ")}</p>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => void downloadCsv(`/reports/export/${rt}?fmt=csv`, `${rt}.csv`)} className="rounded border border-border px-2.5 py-1 text-xs">{t("v3.downloadCsv")}</button>
              <button onClick={() => void downloadCsv(`/reports/export/${rt}?fmt=xlsx`, `${rt}.xlsx`)} className="rounded border border-border px-2.5 py-1 text-xs">{t("v3.downloadExcel")}</button>
              <button onClick={() => void downloadCsv(`/reports/export/${rt}?fmt=pdf`, `${rt}.pdf`)} className="rounded border border-border px-2.5 py-1 text-xs">{t("v3.downloadPdf")}</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function SystemHealthPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { data: health } = useQuery({ queryKey: ["sysHealth"], queryFn: () => apiRequest<Record<string, unknown>>("/system/health") });
  const { data: flags } = useQuery({ queryKey: ["sysFlags"], queryFn: () => apiRequest<Record<string, boolean>>("/system/feature-flags") });
  const { data: dlq } = useQuery({
    queryKey: ["sysDlq"],
    queryFn: () => apiRequest<Array<{ id: string; event_type: string; attempt_count: number; replayed_at: string | null }>>("/system/dead-letters"),
  });
  const replay = useMutation({
    mutationFn: (id: string) => apiRequest(`/system/dead-letters/${id}/replay`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["sysDlq"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.systemHealth")}</h1>
      <div className="card-surface p-4 text-xs">
        <pre>{JSON.stringify(health?.data, null, 2)}</pre>
      </div>
      <div className="card-surface p-4">
        <h2 className="mb-2 text-sm font-semibold">{t("v3.featureFlags")}</h2>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {flags?.data &&
            Object.entries(flags.data).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between rounded border border-border px-3 py-2 text-xs">
                <span className="font-mono">{k}</span>
                <StatusBadge status={v ? "ACTIVE" : "CANCELLED"} />
              </div>
            ))}
        </div>
      </div>
      <div className="card-surface p-4">
        <h2 className="mb-2 text-sm font-semibold">{t("v3.deadLetters")}</h2>
        {dlq?.data.map((d) => (
          <div key={d.id} className="flex items-center justify-between border-b border-border py-2 text-xs">
            <span>{d.event_type} (attempts: {d.attempt_count})</span>
            {!d.replayed_at && (
              <button onClick={() => replay.mutate(d.id)} className="rounded border border-border px-2 py-1">{t("v3.replay")}</button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
