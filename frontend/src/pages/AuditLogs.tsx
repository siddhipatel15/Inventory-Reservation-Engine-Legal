import React from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { AuditLog, PaginatedData } from "../types/api";

export default function AuditLogsPage() {
  const { t } = useTranslation();

  const { data } = useQuery({
    queryKey: ["auditLogs"],
    queryFn: () => apiRequest<PaginatedData<AuditLog>>("/audit-logs?page=1&page_size=50"),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("audit.title")}</h1>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("audit.action")}</th>
              <th className="px-4 py-3">{t("audit.resource")}</th>
              <th className="px-4 py-3">{t("audit.outcome")}</th>
              <th className="px-4 py-3">{t("audit.requestId")}</th>
              <th className="px-4 py-3">{t("common.createdAt")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.items.map((log) => (
              <tr key={log.id}>
                <td className="px-4 py-3 font-mono text-xs">{log.action}</td>
                <td className="px-4 py-3 text-xs">{log.resource_type}</td>
                <td className="px-4 py-3">
                  <StatusBadge status={log.outcome} />
                </td>
                <td className="px-4 py-3 font-mono text-[11px] text-text-secondary">
                  {log.request_id || "—"}
                </td>
                <td className="px-4 py-3 text-xs text-text-secondary">
                  {new Date(log.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
