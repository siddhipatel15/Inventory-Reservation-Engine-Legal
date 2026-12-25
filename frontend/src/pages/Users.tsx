import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { PaginatedData, User, UserRole } from "../types/api";

export default function UsersPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    role: "STAFF" as UserRole,
  });

  const { data } = useQuery({
    queryKey: ["users"],
    queryFn: () => apiRequest<PaginatedData<User>>("/users?page=1&page_size=50"),
  });

  const createMutation = useMutation({
    mutationFn: () => apiRequest<User>("/users", { method: "POST", body: form }),
    onSuccess: () => {
      setForm({ full_name: "", email: "", password: "", role: "STAFF" });
      void qc.invalidateQueries({ queryKey: ["users"] });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (u: User) =>
      apiRequest<User>(`/users/${u.id}`, {
        method: "PATCH",
        body: { is_active: !u.is_active },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["users"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("users.title")}</h1>
      <div className="card-surface grid grid-cols-1 gap-3 p-4 sm:grid-cols-5">
        <input
          value={form.full_name}
          onChange={(e) => setForm({ ...form, full_name: e.target.value })}
          placeholder={t("users.fullName")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          type="email"
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
          placeholder={t("auth.email")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          type="password"
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          placeholder={t("auth.password")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <select
          value={form.role}
          onChange={(e) => setForm({ ...form, role: e.target.value as UserRole })}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        >
          <option value="STAFF">{t("roles.STAFF")}</option>
          <option value="INVENTORY_MANAGER">{t("roles.INVENTORY_MANAGER")}</option>
          <option value="ADMIN">{t("roles.ADMIN")}</option>
        </select>
        <button
          disabled={!form.email || !form.password || createMutation.isPending}
          onClick={() => createMutation.mutate()}
          className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
        >
          {t("users.createUser")}
        </button>
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("users.fullName")}</th>
              <th className="px-4 py-3">{t("auth.email")}</th>
              <th className="px-4 py-3">{t("users.role")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("common.actions")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.items.map((u) => (
              <tr key={u.id}>
                <td className="px-4 py-3 font-medium">{u.full_name}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">{u.email}</td>
                <td className="px-4 py-3 text-xs">{t(`roles.${u.role}`)}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={u.is_active ? "ACTIVE" : "CANCELLED"} />
                </td>
                <td className="px-4 py-3">
                  <button
                    onClick={() => toggleMutation.mutate(u)}
                    className="rounded border border-border px-2.5 py-1 text-xs hover:bg-surface-muted"
                  >
                    {t("users.toggleActive")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
