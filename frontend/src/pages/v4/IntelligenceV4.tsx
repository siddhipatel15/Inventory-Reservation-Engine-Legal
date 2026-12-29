import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../../api/client";

interface AnomalyRow {
  id: string;
  anomaly_type: string;
  detection_method: string;
  anomaly_score: string;
  severity: string;
  status: string;
  explanation: string;
}

interface SimulationRow {
  id: string;
  name: string;
  random_seed: number;
  is_isolated_simulation: boolean;
  results: {
    fulfillment_rate_percent: number;
    stockout_days: number;
    ending_stock: number;
  };
}

export const IntelligenceV4Page: React.FC = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [riskResult, setRiskResult] = useState<{
    risk_level: string;
    heuristic_risk_score: number;
    expected_shortage_quantity: number;
    explanation: string;
  } | null>(null);
  const [simName, setSimName] = useState("Q1 Demand Surge");
  const [demandMult, setDemandMult] = useState("1.5");
  const [supplierDelay, setSupplierDelay] = useState("3");

  const { data: anomalies } = useQuery({
    queryKey: ["v4-anomalies"],
    queryFn: () => apiRequest<AnomalyRow[]>("/intelligence/anomalies"),
  });

  const { data: sims } = useQuery({
    queryKey: ["v4-sims"],
    queryFn: () => apiRequest<SimulationRow[]>("/simulations"),
  });

  const handleRunScan = async () => {
    await apiRequest("/intelligence/anomalies/scan", {
      method: "POST",
      body: { values: [12, 11, 13, 12, 10, 11, 12, 48], method: "z_score", persist: true },
    });
    void qc.invalidateQueries({ queryKey: ["v4-anomalies"] });
  };

  const handleAssessRisk = async () => {
    const res = await apiRequest<{
      risk_level: string;
      heuristic_risk_score: number;
      expected_shortage_quantity: number;
      explanation: string;
    }>("/intelligence/stockout-risk", {
      method: "POST",
      body: {
        available_quantity: 12,
        incoming_quantity: 0,
        safety_stock: 15,
        daily_demand_forecast: 4,
        lead_time_days: 7,
      },
    });
    setRiskResult(res.data);
  };

  const handleRunSimulation = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiRequest("/simulations", {
      method: "POST",
      body: {
        name: simName,
        duration_days: 30,
        starting_stock: 100,
        avg_daily_demand: 5,
        demand_multiplier: Number(demandMult),
        supplier_delay_days: Number(supplierDelay),
        random_seed: 42,
        persist: true,
      },
    });
    void qc.invalidateQueries({ queryKey: ["v4-sims"] });
  };

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-primary/20 bg-primary/5 p-3 text-xs text-text-secondary">
        {t("v4.isolatedBanner")}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card-surface space-y-3 p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">{t("v4.anomalies")}</h2>
            <button onClick={() => void handleRunScan()} className="rounded-lg bg-primary px-3 py-1.5 text-xs font-medium text-white">
              {t("v4.runScan")}
            </button>
          </div>
          <div className="space-y-2 text-xs">
            {(anomalies?.data ?? []).slice(0, 5).map((a) => (
              <div key={a.id} className="rounded border border-border p-2">
                <span className="font-semibold">{a.severity}</span> ({a.detection_method}: {a.anomaly_score}) — {a.explanation}
              </div>
            ))}
          </div>
        </div>

        <div className="card-surface space-y-3 p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">{t("v4.stockoutRisk")}</h2>
            <button onClick={() => void handleAssessRisk()} className="rounded-lg border border-border px-3 py-1.5 text-xs font-medium">
              {t("v4.assessRisk")}
            </button>
          </div>
          <p className="text-xs text-text-secondary">{t("v4.heuristicNotice")}</p>
          {riskResult && (
            <div className="rounded border border-border bg-surface-muted p-3 text-xs">
              <p className="font-semibold">{riskResult.risk_level} ({riskResult.heuristic_risk_score})</p>
              <p className="mt-1">{riskResult.explanation}</p>
            </div>
          )}
        </div>
      </div>

      <div className="card-surface space-y-4 p-4">
        <h2 className="text-base font-semibold">{t("v4.digitalTwin")}</h2>
        <form onSubmit={handleRunSimulation} className="flex flex-wrap gap-3">
          <input
            value={simName}
            onChange={(e) => setSimName(e.target.value)}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          />
          <input
            value={demandMult}
            onChange={(e) => setDemandMult(e.target.value)}
            type="number"
            step="0.1"
            className="w-24 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          />
          <input
            value={supplierDelay}
            onChange={(e) => setSupplierDelay(e.target.value)}
            type="number"
            className="w-24 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          />
          <button className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white">
            {t("v4.runSimulation")}
          </button>
        </form>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border text-xs text-text-secondary">
              <tr>
                <th className="p-2">{t("inventory.name")}</th>
                <th className="p-2">Seed</th>
                <th className="p-2">Fulfillment %</th>
                <th className="p-2">Stockout Days</th>
              </tr>
            </thead>
            <tbody>
              {(sims?.data ?? []).map((s) => (
                <tr key={s.id} className="border-b border-border/60">
                  <td className="p-2">{s.name}</td>
                  <td className="p-2 font-mono">{s.random_seed}</td>
                  <td className="p-2">{s.results.fulfillment_rate_percent}%</td>
                  <td className="p-2">{s.results.stockout_days}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export const WorkflowsV4Page: React.FC = () => {
  const { t } = useTranslation();
  const [wfResult, setWfResult] = useState<{ valid: boolean; errors: string[]; conditions_matched: boolean } | null>(null);
  const { data: workflows } = useQuery({
    queryKey: ["v4-workflows"],
    queryFn: () => apiRequest<Array<{ id: string; name: string; trigger_event: string; is_enabled: boolean }>>("/workflows"),
  });

  const handleTest = async () => {
    const res = await apiRequest<{ valid: boolean; errors: string[]; conditions_matched: boolean }>(
      "/workflows/test-eval",
      {
        method: "POST",
        body: {
          definition_json: {
            trigger: "inventory.low_stock",
            conditions: [{ field: "available", operator: "lt", value: 10 }],
            actions: [{ type: "notify.in_app" }],
          },
          sample_event: { available: 4 },
        },
      },
    );
    setWfResult(res.data);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{t("v4.workflows")}</h1>
        <button onClick={() => void handleTest()} className="rounded-lg bg-primary px-3 py-2 text-sm font-medium text-white">
          {t("v4.validateWorkflow")}
        </button>
      </div>
      {wfResult && (
        <div className="card-surface p-3 text-xs">
          valid={String(wfResult.valid)} | matched={String(wfResult.conditions_matched)}
        </div>
      )}
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="p-3">{t("inventory.name")}</th>
              <th className="p-3">Trigger</th>
              <th className="p-3">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody>
            {(workflows?.data ?? []).map((w) => (
              <tr key={w.id} className="border-b border-border/60">
                <td className="p-3">{w.name}</td>
                <td className="p-3 font-mono">{w.trigger_event}</td>
                <td className="p-3">{w.is_enabled ? t("common.active") : t("common.inactive")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
