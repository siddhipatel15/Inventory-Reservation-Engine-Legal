import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Plus } from "lucide-react";

import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../providers/AuthProvider";
import type { InventoryItem, PaginatedData } from "../types/api";

export default function ProductsPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canWrite = hasRole("ADMIN", "INVENTORY_MANAGER");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    sku: "",
    name: "",
    category: "Stationery",
    unit: "unit",
    total_stock: "0",
    low_stock_threshold: "10",
  });

  const { data } = useQuery({
    queryKey: ["inventory", "products"],
    queryFn: () =>
      apiRequest<PaginatedData<InventoryItem>>("/products?page=1&page_size=50&include_inactive=true"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<InventoryItem>("/products", {
        method: "POST",
        body: {
          ...form,
          total_stock: Number(form.total_stock),
          low_stock_threshold: Number(form.low_stock_threshold),
        },
      }),
    onSuccess: () => {
      setOpen(false);
      setForm({ sku: "", name: "", category: "Stationery", unit: "unit", total_stock: "0", low_stock_threshold: "10" });
      void qc.invalidateQueries({ queryKey: ["inventory"] });
    },
  });

  const deactivateMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/products/${id}/deactivate`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["inventory"] }),
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{t("nav.products")}</h1>
        {canWrite && (
          <button
            onClick={() => setOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-2 text-xs font-medium text-white hover:bg-primary-hover"
          >
            <Plus className="h-3.5 w-3.5" />
            {t("inventory.addProduct")}
          </button>
        )}
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("inventory.sku")}</th>
              <th className="px-4 py-3">{t("inventory.name")}</th>
              <th className="px-4 py-3">{t("inventory.category")}</th>
              <th className="px-4 py-3">{t("inventory.unit")}</th>
              <th className="px-4 py-3">{t("inventory.threshold")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              {canWrite && <th className="px-4 py-3">{t("common.actions")}</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.items.map((p) => (
              <tr key={p.id}>
                <td className="px-4 py-3 font-mono text-xs">{p.sku}</td>
                <td className="px-4 py-3 font-medium">{p.name}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">{p.category}</td>
                <td className="px-4 py-3 text-xs">{p.unit}</td>
                <td className="px-4 py-3 text-xs">{p.low_stock_threshold}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={p.is_active ? p.stock_status : "CANCELLED"} />
                </td>
                {canWrite && (
                  <td className="px-4 py-3">
                    {p.is_active && (
                      <button
                        onClick={() => deactivateMutation.mutate(p.id)}
                        className="rounded border border-border px-2.5 py-1 text-xs text-danger hover:bg-danger/10"
                      >
                        {t("inventory.deactivate")}
                      </button>
                    )}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="card-surface w-full max-w-md space-y-3 p-6">
            <h2 className="text-base font-semibold">{t("inventory.addProduct")}</h2>
            {(["sku", "name", "category", "unit"] as const).map((field) => (
              <div key={field}>
                <label className="mb-1 block text-xs text-text-secondary">{t(`inventory.${field}`)}</label>
                <input
                  value={form[field]}
                  onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
                />
              </div>
            ))}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-text-secondary">{t("inventory.total")}</label>
                <input
                  type="number"
                  min={0}
                  value={form.total_stock}
                  onChange={(e) => setForm({ ...form, total_stock: e.target.value })}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-text-secondary">{t("inventory.threshold")}</label>
                <input
                  type="number"
                  min={0}
                  value={form.low_stock_threshold}
                  onChange={(e) => setForm({ ...form, low_stock_threshold: e.target.value })}
                  className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
                />
              </div>
            </div>
            {createMutation.isError && (
              <p className="text-xs text-danger">{(createMutation.error as Error).message}</p>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button onClick={() => setOpen(false)} className="rounded-lg border border-border px-3 py-2 text-xs">
                {t("common.cancel")}
              </button>
              <button
                disabled={createMutation.isPending}
                onClick={() => createMutation.mutate()}
                className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white"
              >
                {t("common.create")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
