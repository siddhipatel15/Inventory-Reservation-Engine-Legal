import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { RefreshCw, ShieldAlert } from "lucide-react";

import { apiRequest, newIdempotencyKey } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../providers/AuthProvider";
import type { InventoryItem, PaginatedData } from "../types/api";

export default function InventoryPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canWrite = hasRole("ADMIN", "INVENTORY_MANAGER");
  const isAdmin = hasRole("ADMIN");

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<InventoryItem | null>(null);
  const [delta, setDelta] = useState("10");
  const [reason, setReason] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["inventory", page, search, statusFilter],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: "15" });
      if (search.trim()) params.set("search", search.trim());
      if (statusFilter) params.set("stock_status", statusFilter);
      return apiRequest<PaginatedData<InventoryItem>>(`/inventory?${params.toString()}`);
    },
  });

  const adjustMutation = useMutation({
    mutationFn: () =>
      apiRequest<InventoryItem>(`/inventory/${selected!.id}/adjust-stock`, {
        method: "POST",
        body: { delta: Number(delta), reason: reason.trim() || undefined },
        idempotencyKey: newIdempotencyKey("adj"),
      }),
    onSuccess: () => {
      setSelected(null);
      setReason("");
      setFeedback(t("inventory.stockUpdated"));
      void qc.invalidateQueries({ queryKey: ["inventory"] });
      void qc.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  const reconcileMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ is_consistent: boolean; discrepancy_count: number }>("/inventory/reconcile", {
        method: "POST",
      }),
    onSuccess: (res) => {
      setFeedback(
        res.data.is_consistent
          ? t("inventory.reconcileOk")
          : t("inventory.reconcileWarn", { count: res.data.discrepancy_count }),
      );
    },
  });

  const pagination = data?.data.pagination;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{t("inventory.title")}</h1>
        <div className="flex gap-2">
          {isAdmin && (
            <button
              onClick={() => reconcileMutation.mutate()}
              disabled={reconcileMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-medium hover:bg-surface-muted"
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              {t("inventory.reconcile")}
            </button>
          )}
          <button
            onClick={() => void qc.invalidateQueries({ queryKey: ["inventory"] })}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-medium hover:bg-surface-muted"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {t("common.refresh")}
          </button>
        </div>
      </div>

      {feedback && (
        <div className="rounded-lg border border-primary/20 bg-primary/10 px-4 py-2 text-xs font-medium text-primary">
          {feedback}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
          placeholder={t("common.search")}
          className="w-64 rounded-lg border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-primary"
        />
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          aria-label={t("inventory.filterStatus")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm outline-none"
        >
          <option value="">{t("common.all")}</option>
          <option value="IN_STOCK">{t("status.IN_STOCK")}</option>
          <option value="LOW_STOCK">{t("status.LOW_STOCK")}</option>
          <option value="OUT_OF_STOCK">{t("status.OUT_OF_STOCK")}</option>
        </select>
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("inventory.sku")}</th>
              <th className="px-4 py-3">{t("inventory.name")}</th>
              <th className="px-4 py-3">{t("inventory.category")}</th>
              <th className="px-4 py-3 text-right">{t("inventory.total")}</th>
              <th className="px-4 py-3 text-right">{t("inventory.reserved")}</th>
              <th className="px-4 py-3 text-right">{t("inventory.available")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              {canWrite && <th className="px-4 py-3">{t("common.actions")}</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {isLoading && (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-xs text-text-secondary">
                  {t("common.loading")}
                </td>
              </tr>
            )}
            {data?.data.items.map((item) => {
              const pct = item.total_stock > 0 ? Math.round((item.available_stock / item.total_stock) * 100) : 0;
              return (
                <tr key={item.id} className="hover:bg-surface-muted/40">
                  <td className="px-4 py-3 font-mono text-xs">{item.sku}</td>
                  <td className="px-4 py-3 font-medium">{item.name}</td>
                  <td className="px-4 py-3 text-xs text-text-secondary">{item.category}</td>
                  <td className="px-4 py-3 text-right">{item.total_stock}</td>
                  <td className="px-4 py-3 text-right">{item.reserved_stock}</td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex flex-col items-end gap-1">
                      <span className="font-semibold">{item.available_stock}</span>
                      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-surface-muted">
                        <div className="h-full bg-primary" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={item.stock_status} />
                  </td>
                  {canWrite && (
                    <td className="px-4 py-3">
                      <button
                        onClick={() => {
                          setSelected(item);
                          setDelta("10");
                        }}
                        className="rounded border border-border px-2.5 py-1 text-xs font-medium hover:bg-surface-muted"
                      >
                        {t("inventory.adjustStock")}
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {pagination && pagination.total_pages > 1 && (
        <div className="flex items-center justify-between text-xs text-text-secondary">
          <span>{t("common.pageOf", { page: pagination.page, total: pagination.total_pages })}</span>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="rounded border border-border px-3 py-1 disabled:opacity-40"
            >
              {t("common.previous")}
            </button>
            <button
              disabled={page >= pagination.total_pages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded border border-border px-3 py-1 disabled:opacity-40"
            >
              {t("common.next")}
            </button>
          </div>
        </div>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="card-surface w-full max-w-md p-6">
            <h2 className="text-base font-semibold">
              {t("inventory.adjustStock")}: {selected.sku}
            </h2>
            <div className="mt-4 space-y-3">
              <div>
                <label className="mb-1 block text-xs text-text-secondary">{t("inventory.delta")}</label>
                <input
                  type="number"
                  value={delta}
                  onChange={(e) => setDelta(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-text-secondary">{t("common.reason")}</label>
                <input
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
                />
              </div>
              {adjustMutation.isError && (
                <p className="text-xs text-danger">{(adjustMutation.error as Error).message}</p>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={() => setSelected(null)}
                  className="rounded-lg border border-border px-3 py-2 text-xs font-medium"
                >
                  {t("common.cancel")}
                </button>
                <button
                  disabled={adjustMutation.isPending}
                  onClick={() => adjustMutation.mutate()}
                  className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white hover:bg-primary-hover disabled:opacity-60"
                >
                  {t("common.save")}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
