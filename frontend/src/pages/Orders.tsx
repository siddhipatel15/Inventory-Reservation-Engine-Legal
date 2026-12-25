import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest, newIdempotencyKey } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { InventoryItem, Order, PaginatedData } from "../types/api";

export default function OrdersPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [orderRef, setOrderRef] = useState("");
  const [empRef, setEmpRef] = useState("");
  const [department, setDepartment] = useState("");
  const [lines, setLines] = useState<Array<{ inventory_id: string; quantity: number }>>([]);
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: orders } = useQuery({
    queryKey: ["orders"],
    queryFn: () => apiRequest<PaginatedData<Order>>("/orders?page=1&page_size=25"),
  });

  const { data: products } = useQuery({
    queryKey: ["inventory", "select"],
    queryFn: () => apiRequest<PaginatedData<InventoryItem>>("/inventory?page=1&page_size=100"),
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      const orderRes = await apiRequest<Order>("/orders", {
        method: "POST",
        body: {
          order_reference: orderRef.trim(),
          employee_reference: empRef.trim(),
          department: department.trim() || null,
          items: lines.map((l) => ({ product_id: l.inventory_id, requested_quantity: l.quantity })),
        },
        idempotencyKey: newIdempotencyKey("ord"),
      });
      if (lines.length > 0) {
        await apiRequest("/reservations/bulk", {
          method: "POST",
          body: { order_id: orderRes.data.id, items: lines, allow_partial: false },
          idempotencyKey: newIdempotencyKey("bulk"),
        });
      }
      return orderRes;
    },
    onSuccess: () => {
      setOrderRef("");
      setEmpRef("");
      setDepartment("");
      setLines([]);
      setFeedback(t("orders.createOrder"));
      void qc.invalidateQueries({ queryKey: ["orders"] });
      void qc.invalidateQueries({ queryKey: ["reservations"] });
      void qc.invalidateQueries({ queryKey: ["inventory"] });
    },
    onError: (err: Error) => setFeedback(err.message),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("orders.title")}</h1>
      {feedback && (
        <div className="rounded-lg border border-border bg-surface px-4 py-2 text-xs">{feedback}</div>
      )}
      <div className="card-surface space-y-3 p-4">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <input
            value={orderRef}
            onChange={(e) => setOrderRef(e.target.value)}
            placeholder={t("orders.reference")}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          />
          <input
            value={empRef}
            onChange={(e) => setEmpRef(e.target.value)}
            placeholder={t("orders.employee")}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          />
          <input
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            placeholder={t("orders.department")}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          />
        </div>

        {lines.map((line, idx) => (
          <div key={idx} className="flex flex-wrap gap-2">
            <select
              value={line.inventory_id}
              onChange={(e) => {
                const next = [...lines];
                next[idx] = { ...line, inventory_id: e.target.value };
                setLines(next);
              }}
              className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
            >
              <option value="">{t("reservations.product")}</option>
              {products?.data.items.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.name} ({p.available_stock})
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              value={line.quantity}
              onChange={(e) => {
                const next = [...lines];
                next[idx] = { ...line, quantity: Number(e.target.value) };
                setLines(next);
              }}
              className="w-24 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
            />
          </div>
        ))}

        <div className="flex gap-2">
          <button
            onClick={() => setLines([...lines, { inventory_id: "", quantity: 1 }])}
            className="rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-surface-muted"
          >
            + {t("orders.addItem")}
          </button>
          <button
            disabled={!orderRef.trim() || !empRef.trim() || createMutation.isPending}
            onClick={() => createMutation.mutate()}
            className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
          >
            {lines.length > 0 ? t("orders.submitBulk") : t("orders.createOrder")}
          </button>
        </div>
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("orders.reference")}</th>
              <th className="px-4 py-3">{t("orders.employee")}</th>
              <th className="px-4 py-3">{t("orders.department")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("common.createdAt")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {orders?.data.items.map((o) => (
              <tr key={o.id}>
                <td className="px-4 py-3 font-mono text-xs">{o.order_reference}</td>
                <td className="px-4 py-3 text-xs">{o.employee_reference}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">{o.department || "—"}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={o.status} />
                </td>
                <td className="px-4 py-3 text-xs text-text-secondary">
                  {new Date(o.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
