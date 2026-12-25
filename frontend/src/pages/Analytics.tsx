import React from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download } from "lucide-react";

import { apiRequest, downloadCsv } from "../api/client";
import type { AnalyticsOverview } from "../types/api";

export default function AnalyticsPage() {
  const { t } = useTranslation();

  const { data: overview } = useQuery({
    queryKey: ["analytics", "overview", 30],
    queryFn: () => apiRequest<AnalyticsOverview>("/analytics/overview?days=30"),
  });

  const { data: trends } = useQuery({
    queryKey: ["analytics", "trends", 30],
    queryFn: () => apiRequest<Array<Record<string, unknown>>>("/analytics/reservation-trends?days=30"),
  });

  const { data: usage } = useQuery({
    queryKey: ["analytics", "usage", 30],
    queryFn: () =>
      apiRequest<Array<{ sku: string; name: string; total_reserved_quantity: number }>>(
        "/analytics/product-usage?days=30&limit=10",
      ),
  });

  const ov = overview?.data;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{t("analytics.title")}</h1>
        <button
          onClick={() => void downloadCsv("/analytics/product-usage/export?days=30", "product-usage.csv")}
          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-2 text-xs font-medium hover:bg-surface-muted"
        >
          <Download className="h-3.5 w-3.5" />
          {t("common.exportCsv")}
        </button>
      </div>

      {ov && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="card-surface p-5">
            <p className="text-xs text-text-secondary">{t("analytics.utilization")}</p>
            <p className="mt-1 text-2xl font-semibold">{ov.inventory_utilization_percent}%</p>
          </div>
          <div className="card-surface p-5">
            <p className="text-xs text-text-secondary">{t("analytics.confirmationRate")}</p>
            <p className="mt-1 text-2xl font-semibold text-success">{ov.reservation_confirmation_rate}%</p>
          </div>
          <div className="card-surface p-5">
            <p className="text-xs text-text-secondary">{t("analytics.expiryRate")}</p>
            <p className="mt-1 text-2xl font-semibold text-danger">{ov.reservation_expiry_rate}%</p>
          </div>
          <div className="card-surface p-5">
            <p className="text-xs text-text-secondary">{t("analytics.cancellationRate")}</p>
            <p className="mt-1 text-2xl font-semibold text-warning">{ov.reservation_cancellation_rate}%</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="card-surface p-5">
          <h2 className="mb-4 text-sm font-semibold">{t("analytics.reservationTrends")}</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trends?.data || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "var(--text-secondary)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--text-secondary)" }} />
                <Tooltip />
                <Line type="monotone" dataKey="CONFIRMED" stroke="#16A34A" strokeWidth={2} />
                <Line type="monotone" dataKey="ACTIVE" stroke="#2563EB" strokeWidth={2} />
                <Line type="monotone" dataKey="EXPIRED" stroke="#DC2626" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card-surface p-5">
          <h2 className="mb-4 text-sm font-semibold">{t("analytics.topProducts")}</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={usage?.data || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="sku" tick={{ fontSize: 11, fill: "var(--text-secondary)" }} />
                <YAxis tick={{ fontSize: 11, fill: "var(--text-secondary)" }} />
                <Tooltip />
                <Bar dataKey="total_reserved_quantity" fill="#2563EB" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
