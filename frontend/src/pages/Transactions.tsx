import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import type { InventoryTransaction, PaginatedData } from "../types/api";

export default function TransactionsPage() {
  const { t } = useTranslation();
  const [txType, setTxType] = useState("");

  const { data } = useQuery({
    queryKey: ["transactions", txType],
    queryFn: () => {
      const qs = new URLSearchParams({ page: "1", page_size: "30" });
      if (txType) qs.set("transaction_type", txType);
      return apiRequest<PaginatedData<InventoryTransaction>>(
        `/inventory/transactions?${qs.toString()}`,
      );
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{t("transactions.title")}</h1>
        <select
          value={txType}
          onChange={(e) => setTxType(e.target.value)}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-xs"
        >
          <option value="">{t("common.all")}</option>
          {[
            "STOCK_ADDED",
            "STOCK_REMOVED",
            "STOCK_ADJUSTED",
            "RESERVED",
            "CONFIRMED",
            "CANCELLED",
            "EXPIRED",
          ].map((type) => (
            <option key={type} value={type}>
              {type}
            </option>
          ))}
        </select>
      </div>

      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("transactions.type")}</th>
              <th className="px-4 py-3 text-right">{t("reservations.quantity")}</th>
              <th className="px-4 py-3 text-right">{t("transactions.beforeTotal")}</th>
              <th className="px-4 py-3 text-right">{t("transactions.afterTotal")}</th>
              <th className="px-4 py-3 text-right">{t("transactions.beforeReserved")}</th>
              <th className="px-4 py-3 text-right">{t("transactions.afterReserved")}</th>
              <th className="px-4 py-3">{t("common.reason")}</th>
              <th className="px-4 py-3">{t("common.createdAt")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.items.map((tx) => (
              <tr key={tx.id}>
                <td className="px-4 py-3 font-mono text-xs">{tx.transaction_type}</td>
                <td className="px-4 py-3 text-right">{tx.quantity}</td>
                <td className="px-4 py-3 text-right">{tx.total_quantity_before}</td>
                <td className="px-4 py-3 text-right font-medium">{tx.total_quantity_after}</td>
                <td className="px-4 py-3 text-right">{tx.reserved_quantity_before}</td>
                <td className="px-4 py-3 text-right font-medium">{tx.reserved_quantity_after}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">{tx.reason || "—"}</td>
                <td className="px-4 py-3 text-xs text-text-secondary">
                  {new Date(tx.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
