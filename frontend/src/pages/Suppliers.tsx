import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { Supplier } from "../types/api";

export default function SuppliersPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [form, setForm] = useState({ name: "", email: "", phone: "", address: "" });

  const { data } = useQuery({
    queryKey: ["suppliers"],
    queryFn: () => apiRequest<Supplier[]>("/suppliers"),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      apiRequest<Supplier>("/suppliers", {
        method: "POST",
        body: {
          name: form.name.trim(),
          email: form.email.trim() || null,
          phone: form.phone.trim() || null,
          address: form.address.trim() || null,
        },
      }),
    onSuccess: () => {
      setForm({ name: "", email: "", phone: "", address: "" });
      void qc.invalidateQueries({ queryKey: ["suppliers"] });
    },
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("catalog.suppliersTitle")}</h1>
      <div className="card-surface grid grid-cols-1 gap-3 p-4 sm:grid-cols-5">
        <input
          value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })}
          placeholder={t("inventory.name")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
          placeholder={t("catalog.email")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={form.phone}
          onChange={(e) => setForm({ ...form, phone: e.target.value })}
          placeholder={t("catalog.phone")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={form.address}
          onChange={(e) => setForm({ ...form, address: e.target.value })}
          placeholder={t("catalog.address")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <button
          disabled={!form.name.trim() || addMutation.isPending}
          onClick={() => addMutation.mutate()}
          className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
        >
          {t("catalog.addSupplier")}
        </button>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("inventory.name")}</th>
              <th className="px-4 py-3">{t("catalog.email")}</th>
              <th className="px-4 py-3">{t("catalog.phone")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3 font-medium">{s.name}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">{s.email || "—"}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">{s.phone || "—"}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={s.is_active ? "ACTIVE" : "CANCELLED"} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
