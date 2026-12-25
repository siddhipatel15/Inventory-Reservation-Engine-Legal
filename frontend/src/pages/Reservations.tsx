import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { ApiClientError, apiRequest, newIdempotencyKey } from "../api/client";
import { CountdownTimer } from "../components/ui/CountdownTimer";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { InventoryItem, Order, PaginatedData, Reservation } from "../types/api";

export default function ReservationsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [orderId, setOrderId] = useState("");
  const [inventoryId, setInventoryId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ["reservations", statusFilter],
    queryFn: () => {
      const qs = new URLSearchParams({ page: "1", page_size: "25" });
      if (statusFilter) qs.set("status", statusFilter);
      return apiRequest<PaginatedData<Reservation>>(`/reservations?${qs.toString()}`);
    },
  });

  const { data: orders } = useQuery({
    queryKey: ["orders", "select"],
    queryFn: () => apiRequest<PaginatedData<Order>>("/orders?page=1&page_size=100"),
  });

  const { data: inventory } = useQuery({
    queryKey: ["inventory", "select"],
    queryFn: () => apiRequest<PaginatedData<InventoryItem>>("/inventory?page=1&page_size=100"),
  });

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ["reservations"] });
    void qc.invalidateQueries({ queryKey: ["inventory"] });
    void qc.invalidateQueries({ queryKey: ["orders"] });
    void qc.invalidateQueries({ queryKey: ["analytics"] });
  };

  const handleErr = (err: unknown) => {
    if (err instanceof ApiClientError && err.status === 409) {
      setFeedback(`${err.message} ${t("reservations.conflictHint")}`);
      invalidateAll();
    } else {
      setFeedback((err as Error).message);
    }
  };

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<Reservation>("/reservations", {
        method: "POST",
        body: { order_id: orderId, inventory_id: inventoryId, quantity: Number(quantity) },
        idempotencyKey: newIdempotencyKey("res"),
      }),
    onSuccess: (res) => {
      setFeedback(res.message);
      invalidateAll();
    },
    onError: handleErr,
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "confirm" | "cancel" | "extend" }) =>
      apiRequest<Reservation>(`/reservations/${id}/${action}`, {
        method: "POST",
        body: action === "extend" ? { extension_minutes: 15 } : undefined,
      }),
    onSuccess: (res) => {
      setFeedback(res.message);
      invalidateAll();
    },
    onError: handleErr,
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{t("reservations.title")}</h1>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-xs"
        >
          <option value="">{t("common.all")}</option>
          <option value="ACTIVE">{t("status.ACTIVE")}</option>
          <option value="CONFIRMED">{t("status.CONFIRMED")}</option>
          <option value="CANCELLED">{t("status.CANCELLED")}</option>
          <option value="EXPIRED">{t("status.EXPIRED")}</option>
        </select>
      </div>

      {feedback && (
        <div className="rounded-lg border border-border bg-surface px-4 py-2 text-xs">{feedback}</div>
      )}

      <div className="card-surface grid grid-cols-1 gap-3 p-4 sm:grid-cols-4">
        <select
          value={orderId}
          onChange={(e) => setOrderId(e.target.value)}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        >
          <option value="">{t("reservations.order")}</option>
          {orders?.data.items.map((o) => (
            <option key={o.id} value={o.id}>
              {o.order_reference}
            </option>
          ))}
        </select>
        <select
          value={inventoryId}
          onChange={(e) => setInventoryId(e.target.value)}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        >
          <option value="">{t("reservations.product")}</option>
          {inventory?.data.items.map((p) => (
            <option key={p.id} value={p.id}>
              {p.sku} — {p.name} ({p.available_stock})
            </option>
          ))}
        </select>
        <input
          type="number"
          min={1}
          value={quantity}
          onChange={(e) => setQuantity(e.target.value)}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <button
          disabled={!orderId || !inventoryId || createMutation.isPending}
          onClick={() => createMutation.mutate()}
          className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
        >
          {t("reservations.create")}
        </button>
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("reservations.reference")}</th>
              <th className="px-4 py-3 text-right">{t("reservations.quantity")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("reservations.remaining")}</th>
              <th className="px-4 py-3">{t("common.actions")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.items.map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-3 font-mono text-xs">
                  {r.reservation_reference || r.id.slice(0, 8)}
                </td>
                <td className="px-4 py-3 text-right">{r.quantity}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={r.status} />
                </td>
                <td className="px-4 py-3">
                  {r.status === "ACTIVE" ? (
                    <CountdownTimer expiresAt={r.expires_at} />
                  ) : (
                    <span className="text-xs text-text-secondary">—</span>
                  )}
                </td>
                <td className="px-4 py-3">
                  {r.status === "ACTIVE" && (
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        disabled={actionMutation.isPending}
                        onClick={() => {
                          if (window.confirm(t("reservations.confirmPrompt"))) {
                            actionMutation.mutate({ id: r.id, action: "confirm" });
                          }
                        }}
                        className="rounded border border-emerald-500/40 px-2 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-500/10 dark:text-emerald-300"
                      >
                        {t("reservations.confirmAction")}
                      </button>
                      <button
                        disabled={actionMutation.isPending}
                        onClick={() => actionMutation.mutate({ id: r.id, action: "extend" })}
                        className="rounded border border-border px-2 py-1 text-xs font-medium hover:bg-surface-muted"
                      >
                        {t("reservations.extendAction")}
                      </button>
                      <button
                        disabled={actionMutation.isPending}
                        onClick={() => {
                          if (window.confirm(t("reservations.cancelPrompt"))) {
                            actionMutation.mutate({ id: r.id, action: "cancel" });
                          }
                        }}
                        className="rounded border border-danger/40 px-2 py-1 text-xs font-medium text-danger hover:bg-danger/10"
                      >
                        {t("reservations.cancelAction")}
                      </button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
