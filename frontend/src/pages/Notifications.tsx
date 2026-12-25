import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import type { NotificationItem, PaginatedData } from "../types/api";

export default function NotificationsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();

  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiRequest<PaginatedData<NotificationItem>>("/notifications?page=1&page_size=50"),
  });

  const markRead = useMutation({
    mutationFn: (id: string) => apiRequest(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["notifications"] });
      void qc.invalidateQueries({ queryKey: ["unreadCount"] });
    },
  });

  const markAll = useMutation({
    mutationFn: () => apiRequest("/notifications/read-all", { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["notifications"] });
      void qc.invalidateQueries({ queryKey: ["unreadCount"] });
    },
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{t("notifications.title")}</h1>
        <button
          onClick={() => markAll.mutate()}
          className="rounded-lg border border-border bg-surface px-3 py-2 text-xs font-medium hover:bg-surface-muted"
        >
          {t("notifications.markAllRead")}
        </button>
      </div>
      <div className="space-y-2">
        {data?.data.items.length === 0 && (
          <div className="card-surface p-8 text-center text-xs text-text-secondary">
            {t("common.noData")}
          </div>
        )}
        {data?.data.items.map((n) => (
          <div
            key={n.id}
            className={`card-surface flex items-center justify-between gap-4 p-4 ${
              n.is_read ? "opacity-70" : "border-primary/40"
            }`}
          >
            <div>
              <p className="text-sm font-medium">{n.message}</p>
              <p className="mt-1 text-xs text-text-secondary">
                {n.notification_type} · {new Date(n.created_at).toLocaleString()}
              </p>
            </div>
            {!n.is_read && (
              <button
                onClick={() => markRead.mutate(n.id)}
                className="shrink-0 rounded border border-border px-2.5 py-1 text-xs font-medium hover:bg-surface-muted"
              >
                {t("notifications.markRead")}
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
