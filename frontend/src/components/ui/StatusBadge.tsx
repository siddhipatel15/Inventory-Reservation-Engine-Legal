import React from "react";
import { useTranslation } from "react-i18next";

const STATUS_STYLES: Record<string, string> = {
  IN_STOCK: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20",
  CONFIRMED: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20",
  SUCCESS: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/20",
  LOW_STOCK: "bg-amber-500/10 text-amber-700 dark:text-amber-300 border-amber-500/20",
  ACTIVE: "bg-blue-500/10 text-blue-700 dark:text-blue-300 border-blue-500/20",
  RESERVED: "bg-blue-500/10 text-blue-700 dark:text-blue-300 border-blue-500/20",
  PENDING: "bg-slate-500/10 text-slate-700 dark:text-slate-300 border-slate-500/20",
  CANCELLED: "bg-slate-500/10 text-slate-700 dark:text-slate-300 border-slate-500/20",
  OUT_OF_STOCK: "bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/20",
  EXPIRED: "bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/20",
  FAILURE: "bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/20",
  DENIED: "bg-red-500/10 text-red-700 dark:text-red-300 border-red-500/20",
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const { t } = useTranslation();
  const style = STATUS_STYLES[status] || STATUS_STYLES.PENDING;
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${style}`}>
      {t(`status.${status}`, { defaultValue: status })}
    </span>
  );
};
