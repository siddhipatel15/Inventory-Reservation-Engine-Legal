import React, { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../../api/client";
import { useAuth } from "../../providers/AuthProvider";
import {
  clearOfflineDrafts,
  listOfflineDrafts,
  type OfflineDraftItem,
} from "../../offline/queue";

interface BudgetRow {
  id: string;
  name: string;
  financial_year: string;
  currency: string;
  allocated_amount: string;
  committed_amount: string;
  remaining_amount: string;
  status: string;
}

interface AssetRow {
  id: string;
  asset_tag: string;
  name: string;
  category: string;
  status: string;
  condition: string;
}

interface ReturnRow {
  id: string;
  return_reference: string;
  return_type: string;
  requested_quantity: number;
  restocked_quantity: number;
  damaged_quantity: number;
  status: string;
}

interface ApiKeyRow {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  revoked_at: string | null;
}

interface WebhookRow {
  id: string;
  name: string;
  url: string;
  is_enabled: boolean;
  failure_count: number;
}

interface SessionRow {
  id: string;
  device_label: string | null;
  ip_prefix: string | null;
  last_active_at: string;
  revoked_at: string | null;
}

export const BudgetsPage: React.FC = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [fy, setFy] = useState("2026-27");
  const [amount, setAmount] = useState("10000");

  const { data } = useQuery({
    queryKey: ["v4-budgets"],
    queryFn: () => apiRequest<BudgetRow[]>("/budgets"),
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await apiRequest("/budgets", {
      method: "POST",
      body: { name, financial_year: fy, allocated_amount: amount, currency: "USD" },
    });
    setName("");
    void qc.invalidateQueries({ queryKey: ["v4-budgets"] });
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v4.budgets")}</h1>
      <form onSubmit={handleCreate} className="card-surface flex flex-wrap gap-3 p-4">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t("v4.budgets")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={fy}
          onChange={(e) => setFy(e.target.value)}
          className="w-28 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          type="number"
          min="0"
          step="0.01"
          className="w-32 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <button className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white">
          {t("v4.createBudget")}
        </button>
      </form>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="p-3">{t("v4.budgets")}</th>
              <th className="p-3">FY</th>
              <th className="p-3">{t("inventory.total")}</th>
              <th className="p-3">{t("inventory.reserved")}</th>
              <th className="p-3">{t("inventory.available")}</th>
            </tr>
          </thead>
          <tbody>
            {(data?.data ?? []).map((b) => (
              <tr key={b.id} className="border-b border-border/60">
                <td className="p-3 font-medium">{b.name}</td>
                <td className="p-3">{b.financial_year}</td>
                <td className="p-3">{b.currency} {b.allocated_amount}</td>
                <td className="p-3">{b.committed_amount}</td>
                <td className="p-3 font-semibold">{b.remaining_amount}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const AssetsPage: React.FC = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [tag, setTag] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState("laptop");

  const { data } = useQuery({
    queryKey: ["v4-assets"],
    queryFn: () => apiRequest<AssetRow[]>("/assets"),
  });

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tag.trim() || !name.trim()) return;
    await apiRequest("/assets", {
      method: "POST",
      body: { asset_tag: tag, name, category },
    });
    setTag("");
    setName("");
    void qc.invalidateQueries({ queryKey: ["v4-assets"] });
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v4.assets")}</h1>
      <form onSubmit={handleRegister} className="card-surface flex flex-wrap gap-3 p-4">
        <input
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          placeholder="AST-001"
          className="w-36 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t("inventory.name")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="w-36 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <button className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white">
          {t("v4.registerAsset")}
        </button>
      </form>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="p-3">Tag</th>
              <th className="p-3">{t("inventory.name")}</th>
              <th className="p-3">{t("inventory.category")}</th>
              <th className="p-3">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody>
            {(data?.data ?? []).map((a) => (
              <tr key={a.id} className="border-b border-border/60">
                <td className="p-3 font-mono">{a.asset_tag}</td>
                <td className="p-3">{a.name}</td>
                <td className="p-3">{a.category}</td>
                <td className="p-3">{a.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const ReturnsPage: React.FC = () => {
  const { t } = useTranslation();
  const { data } = useQuery({
    queryKey: ["v4-returns"],
    queryFn: () => apiRequest<ReturnRow[]>("/returns"),
  });

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v4.returns")}</h1>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="p-3">{t("reservations.reference")}</th>
              <th className="p-3">{t("transactions.type")}</th>
              <th className="p-3">{t("reservations.requestedQty")}</th>
              <th className="p-3">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody>
            {(data?.data ?? []).map((r) => (
              <tr key={r.id} className="border-b border-border/60">
                <td className="p-3 font-mono">{r.return_reference}</td>
                <td className="p-3">{r.return_type}</td>
                <td className="p-3">{r.requested_quantity}</td>
                <td className="p-3">{r.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const OfflineSyncPage: React.FC = () => {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [drafts, setDrafts] = useState<OfflineDraftItem[]>([]);

  useEffect(() => {
    if (!user) return;
    void listOfflineDrafts(user.id).then(setDrafts).catch(() => setDrafts([]));
  }, [user]);

  const { data: statusData } = useQuery({
    queryKey: ["v4-sync-status"],
    queryFn: () =>
      apiRequest<Array<{ client_op_id: string; operation_type: string; status: string }>>(
        "/sync/status",
      ),
  });

  const handlePush = async () => {
    if (!user || drafts.length === 0) return;
    await apiRequest("/sync/push", { method: "POST", body: { operations: drafts } });
    await clearOfflineDrafts(user.id);
    setDrafts([]);
    void qc.invalidateQueries({ queryKey: ["v4-sync-status"] });
  };

  const handleClear = async () => {
    if (!user) return;
    await clearOfflineDrafts(user.id);
    setDrafts([]);
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v4.offlineSync")}</h1>
      <div className="card-surface flex items-center justify-between p-4">
        <span className="text-sm">{t("v4.pendingOps")}: <strong>{drafts.length}</strong></span>
        <div className="flex gap-2">
          <button
            onClick={() => void handlePush()}
            className="rounded-lg bg-primary px-3 py-1.5 text-sm font-medium text-white"
          >
            {t("v4.pushQueue")}
          </button>
          <button
            onClick={() => void handleClear()}
            className="rounded-lg border border-border px-3 py-1.5 text-sm"
          >
            {t("v4.clearQueue")}
          </button>
        </div>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="p-3">ID</th>
              <th className="p-3">{t("transactions.type")}</th>
              <th className="p-3">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody>
            {(statusData?.data ?? []).map((s) => (
              <tr key={s.client_op_id} className="border-b border-border/60">
                <td className="p-3 font-mono">{s.client_op_id}</td>
                <td className="p-3">{s.operation_type}</td>
                <td className="p-3">{s.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const IntegrationsPage: React.FC = () => {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [keyName, setKeyName] = useState("");
  const [shownKey, setShownKey] = useState<string | null>(null);
  const [whName, setWhName] = useState("");
  const [whUrl, setWhUrl] = useState("https://");

  const { data: keys } = useQuery({
    queryKey: ["v4-api-keys"],
    queryFn: () => apiRequest<ApiKeyRow[]>("/api-keys"),
  });
  const { data: hooks } = useQuery({
    queryKey: ["v4-webhooks"],
    queryFn: () => apiRequest<WebhookRow[]>("/webhooks"),
  });

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!keyName.trim()) return;
    const res = await apiRequest<{ api_key_once: string }>("/api-keys", {
      method: "POST",
      body: { name: keyName, scopes: ["inventory:read"] },
    });
    setShownKey(res.data.api_key_once);
    setKeyName("");
    void qc.invalidateQueries({ queryKey: ["v4-api-keys"] });
  };

  const handleCreateWebhook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!whName.trim() || !whUrl.trim()) return;
    await apiRequest("/webhooks", {
      method: "POST",
      body: { name: whName, url: whUrl, subscribed_events: ["reservation.created"] },
    });
    setWhName("");
    void qc.invalidateQueries({ queryKey: ["v4-webhooks"] });
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v4.integrations")}</h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card-surface space-y-4 p-4">
          <form onSubmit={handleCreateKey} className="flex gap-2">
            <input
              value={keyName}
              onChange={(e) => setKeyName(e.target.value)}
              placeholder={t("v4.createKey")}
              className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
            />
            <button className="rounded-lg bg-primary px-3 py-2 text-sm font-medium text-white">
              {t("common.create")}
            </button>
          </form>
          {shownKey && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs">
              <p className="font-semibold">{t("v4.secretShownOnce")}</p>
              <p className="mt-1 break-all font-mono">{shownKey}</p>
            </div>
          )}
          <div className="space-y-2 text-sm">
            {(keys?.data ?? []).map((k) => (
              <div key={k.id} className="flex items-center justify-between border-b border-border/60 pb-2">
                <span>{k.name} <span className="font-mono text-xs text-text-secondary">({k.key_prefix}...)</span></span>
                {!k.revoked_at && (
                  <button
                    onClick={() => void apiRequest(`/api-keys/${k.id}/revoke`, { method: "POST" }).then(() => qc.invalidateQueries({ queryKey: ["v4-api-keys"] }))}
                    className="text-xs text-danger hover:underline"
                  >
                    {t("v4.revoke")}
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="card-surface space-y-4 p-4">
          <form onSubmit={handleCreateWebhook} className="space-y-2">
            <input
              value={whName}
              onChange={(e) => setWhName(e.target.value)}
              placeholder={t("v4.createWebhook")}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
            />
            <div className="flex gap-2">
              <input
                value={whUrl}
                onChange={(e) => setWhUrl(e.target.value)}
                className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
              />
              <button className="rounded-lg bg-primary px-3 py-2 text-sm font-medium text-white">
                {t("common.create")}
              </button>
            </div>
          </form>
          <div className="space-y-2 text-sm">
            {(hooks?.data ?? []).map((h) => (
              <div key={h.id} className="flex items-center justify-between border-b border-border/60 pb-2">
                <span className="truncate">{h.name}</span>
                <span className="text-xs text-text-secondary">{h.is_enabled ? t("common.active") : t("common.inactive")}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

export const SecurityOpsV4Page: React.FC = () => {
  const { t } = useTranslation();
  const [mfaSecret, setMfaSecret] = useState<string | null>(null);
  const [totpCode, setTotpCode] = useState("");
  const [mfaMsg, setMfaMsg] = useState<string | null>(null);
  const [chainResult, setChainResult] = useState<{ valid: boolean; checked: number; error: string | null } | null>(null);

  const { data: sessions } = useQuery({
    queryKey: ["v4-sessions"],
    queryFn: () => apiRequest<SessionRow[]>("/auth/sessions"),
  });

  const handleEnroll = async () => {
    const res = await apiRequest<{ secret_once: string }>("/auth/mfa/enroll", { method: "POST" });
    setMfaSecret(res.data.secret_once);
    setMfaMsg(res.message);
  };

  const handleVerify = async () => {
    const res = await apiRequest<{ is_enabled: boolean }>("/auth/mfa/verify", {
      method: "POST",
      body: { code: totpCode },
    });
    setMfaMsg(res.message);
  };

  const handleVerifyChain = async () => {
    const res = await apiRequest<{ valid: boolean; checked: number; error: string | null }>("/audit/integrity/verify");
    setChainResult(res.data);
  };

  const handleCheckpoint = async () => {
    await apiRequest("/audit/integrity/checkpoint", {
      method: "POST",
      body: { chain_id: "primary", payload_summary: { note: "manual_checkpoint" } },
    });
    void handleVerifyChain();
  };

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v4.mfaSessions")} & {t("v4.auditIntegrity")}</h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card-surface space-y-3 p-4">
          <button onClick={() => void handleEnroll()} className="rounded-lg bg-primary px-3 py-2 text-sm font-medium text-white">
            {t("v4.enrollMfa")}
          </button>
          {mfaSecret && (
            <div className="rounded-lg bg-surface-muted p-3 text-xs">
              <p>{t("v4.secretShownOnce")}</p>
              <p className="mt-1 font-mono">{mfaSecret}</p>
            </div>
          )}
          <div className="flex gap-2">
            <input
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              placeholder="000000"
              className="w-32 rounded-lg border border-border bg-surface px-3 py-2 text-sm font-mono"
            />
            <button onClick={() => void handleVerify()} className="rounded-lg border border-border px-3 py-2 text-sm">
              {t("v4.verifyMfa")}
            </button>
          </div>
          {mfaMsg && <p className="text-xs text-text-secondary">{mfaMsg}</p>}
        </div>

        <div className="card-surface space-y-3 p-4">
          <p className="text-xs text-text-secondary">{t("v4.tamperEvidentNotice")}</p>
          <div className="flex gap-2">
            <button onClick={() => void handleCheckpoint()} className="rounded-lg bg-primary px-3 py-2 text-sm font-medium text-white">
              {t("v4.createCheckpoint")}
            </button>
            <button onClick={() => void handleVerifyChain()} className="rounded-lg border border-border px-3 py-2 text-sm">
              {t("v4.verifyChain")}
            </button>
          </div>
          {chainResult && (
            <p className={`text-sm font-medium ${chainResult.valid ? "text-emerald-600" : "text-danger"}`}>
              {chainResult.valid ? "VALID" : "INVALID"} ({chainResult.checked}) {chainResult.error ?? ""}
            </p>
          )}
        </div>
      </div>

      <div className="card-surface overflow-x-auto p-4">
        <h2 className="mb-3 text-sm font-semibold">{t("v4.mfaSessions")}</h2>
        <table className="w-full text-left text-sm">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="p-2">Device</th>
              <th className="p-2">IP</th>
              <th className="p-2">{t("common.updatedAt")}</th>
            </tr>
          </thead>
          <tbody>
            {(sessions?.data ?? []).map((s) => (
              <tr key={s.id} className="border-b border-border/60">
                <td className="p-2">{s.device_label ?? "-"}</td>
                <td className="p-2 font-mono">{s.ip_prefix ?? "-"}</td>
                <td className="p-2">{s.last_active_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
