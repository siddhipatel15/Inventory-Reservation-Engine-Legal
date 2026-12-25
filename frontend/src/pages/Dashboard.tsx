import React from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Boxes, CheckCircle2, Clock, Package } from "lucide-react";

import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useAuth } from "../providers/AuthProvider";
import type { AnalyticsOverview, PaginatedData, Reservation } from "../types/api";

const PIE_COLORS = ["#2563EB", "#16A34A", "#64748B", "#DC2626"];

export default function DashboardPage() {
  const { t } = useTranslation();
  const { hasRole } = useAuth();
  const canViewAnalytics = hasRole("ADMIN", "INVENTORY_MANAGER");

  const { data: overviewRes } = useQuery({
    queryKey: ["analytics", "overview", 30],
    queryFn: () => apiRequest<AnalyticsOverview>("/analytics/overview?days=30"),
    enabled: canViewAnalytics,
  });

  const { data: recentRes, isLoading: loadingRes } = useQuery({
    queryKey: ["reservations", "recent"],
    queryFn: () => apiRequest<PaginatedData<Reservation>>("/reservations?page=1&page_size=5"),
  });

  const overview = overviewRes?.data;

  const pieData = overview
    ? [
        { name: t("status.ACTIVE"), value: overview.pending_reservations },
        { name: t("status.CONFIRMED"), value: overview.confirmed_reservations },
        { name: t("status.CANCELLED"), value: overview.cancelled_reservations },
        { name: t("status.EXPIRED"), value: overview.expired_reservations },
      ].filter((d) => d.value > 0)
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{t("dashboard.title")}</h1>
          <p className="text-sm text-text-secondary">{t("dashboard.subtitle")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/reservations"
            className="rounded-lg bg-primary px-3.5 py-2 text-xs font-medium text-white hover:bg-primary-hover"
          >
            {t("dashboard.newReservation")}
          </Link>
          <Link
            to="/orders"
            className="rounded-lg border border-border bg-surface px-3.5 py-2 text-xs font-medium hover:bg-surface-muted"
          >
            {t("dashboard.newOrder")}
          </Link>
          <Link
            to="/inventory"
            className="rounded-lg border border-border bg-surface px-3.5 py-2 text-xs font-medium hover:bg-surface-muted"
          >
            {t("dashboard.viewInventory")}
          </Link>
        </div>
      </div>

      {canViewAnalytics && overview && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="card-surface p-5">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>{t("dashboard.totalProducts")}</span>
                <Package className="h-4 w-4 text-primary" />
              </div>
              <p className="mt-2 text-2xl font-semibold">{overview.total_products}</p>
            </div>
            <div className="card-surface p-5">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>{t("dashboard.availableStock")}</span>
                <Boxes className="h-4 w-4 text-success" />
              </div>
              <p className="mt-2 text-2xl font-semibold">{overview.available_stock}</p>
            </div>
            <div className="card-surface p-5">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>{t("dashboard.activeReservations")}</span>
                <Clock className="h-4 w-4 text-primary" />
              </div>
              <p className="mt-2 text-2xl font-semibold">{overview.pending_reservations}</p>
            </div>
            <div className="card-surface p-5">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>{t("dashboard.lowStockItems")}</span>
                <AlertTriangle className="h-4 w-4 text-warning" />
              </div>
              <p className="mt-2 text-2xl font-semibold">
                {overview.low_stock_products + overview.out_of_stock_products}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="card-surface p-5">
              <h2 className="mb-4 text-sm font-semibold">{t("dashboard.inventoryByCategory")}</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={overview.inventory_by_category}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="category" tick={{ fontSize: 11, fill: "var(--text-secondary)" }} />
                    <YAxis tick={{ fontSize: 11, fill: "var(--text-secondary)" }} />
                    <Tooltip />
                    <Bar dataKey="available_stock" fill="#16A34A" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="reserved_stock" fill="#2563EB" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card-surface p-5">
              <h2 className="mb-4 text-sm font-semibold">{t("dashboard.reservationDistribution")}</h2>
              <div className="h-64">
                {pieData.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-xs text-text-secondary">
                    {t("common.noData")}
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={pieData} dataKey="value" nameKey="name" outerRadius={85} label>
                        {pieData.map((_, idx) => (
                          <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                )}
              </div>
            </div>
          </div>
        </>
      )}

      <div className="card-surface overflow-hidden">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <CheckCircle2 className="h-4 w-4 text-primary" />
            {t("dashboard.recentReservations")}
          </h2>
          <Link to="/reservations" className="text-xs font-medium text-primary hover:underline">
            {t("common.all")}
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-surface-muted text-xs text-text-secondary">
              <tr>
                <th className="px-5 py-2.5">{t("reservations.reference")}</th>
                <th className="px-5 py-2.5">{t("reservations.quantity")}</th>
                <th className="px-5 py-2.5">{t("common.status")}</th>
                <th className="px-5 py-2.5">{t("reservations.expiresAt")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {loadingRes && (
                <tr>
                  <td colSpan={4} className="px-5 py-6 text-center text-xs text-text-secondary">
                    {t("common.loading")}
                  </td>
                </tr>
              )}
              {!loadingRes && (!recentRes || recentRes.data.items.length === 0) && (
                <tr>
                  <td colSpan={4} className="px-5 py-6 text-center text-xs text-text-secondary">
                    {t("common.noData")}
                  </td>
                </tr>
              )}
              {recentRes?.data.items.map((r) => (
                <tr key={r.id} className="hover:bg-surface-muted/50">
                  <td className="px-5 py-3 font-mono text-xs">{r.reservation_reference || r.id.slice(0, 8)}</td>
                  <td className="px-5 py-3">{r.quantity}</td>
                  <td className="px-5 py-3">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="px-5 py-3 text-xs text-text-secondary">
                    {new Date(r.expires_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
