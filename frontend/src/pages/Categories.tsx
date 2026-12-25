import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import type { Category } from "../types/api";

export default function CategoriesPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const { data } = useQuery({
    queryKey: ["categories"],
    queryFn: () => apiRequest<Category[]>("/categories"),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      apiRequest<Category>("/categories", {
        method: "POST",
        body: { name: name.trim(), description: description.trim() || null },
      }),
    onSuccess: () => {
      setName("");
      setDescription("");
      void qc.invalidateQueries({ queryKey: ["categories"] });
    },
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("catalog.categoriesTitle")}</h1>
      <div className="card-surface flex flex-wrap gap-3 p-4">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t("inventory.name")}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder={t("catalog.description")}
          className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <button
          disabled={!name.trim() || addMutation.isPending}
          onClick={() => addMutation.mutate()}
          className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
        >
          {t("catalog.addCategory")}
        </button>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {data?.data.map((c) => (
          <div key={c.id} className="card-surface p-4">
            <h3 className="font-semibold">{c.name}</h3>
            <p className="mt-1 text-xs text-text-secondary">{c.description || "—"}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
