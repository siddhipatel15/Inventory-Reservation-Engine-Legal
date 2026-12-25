import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest } from "../api/client";
import { useAuth } from "../providers/AuthProvider";
import { useTheme } from "../providers/ThemeProvider";

export default function SettingsPage() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const pwMutation = useMutation({
    mutationFn: () =>
      apiRequest("/auth/change-password", {
        method: "POST",
        body: { current_password: currentPassword, new_password: newPassword },
      }),
    onSuccess: () => {
      setCurrentPassword("");
      setNewPassword("");
      setMsg(t("settings.passwordChanged"));
    },
    onError: (err: Error) => setMsg(err.message),
  });

  const changeLanguage = (lng: string) => {
    void i18n.changeLanguage(lng);
    window.localStorage.setItem("ire_lang", lng);
  };

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-xl font-semibold">{t("settings.title")}</h1>

      <div className="card-surface space-y-2 p-5">
        <h2 className="text-sm font-semibold">{t("settings.profile")}</h2>
        <p className="text-sm">{user?.full_name}</p>
        <p className="text-xs text-text-secondary">{user?.email}</p>
        <p className="text-xs text-text-secondary">{user ? t(`roles.${user.role}`) : ""}</p>
      </div>

      <div className="card-surface space-y-4 p-5">
        <h2 className="text-sm font-semibold">{t("settings.preferences")}</h2>
        <div className="flex flex-wrap items-center gap-4">
          <select
            value={i18n.language}
            onChange={(e) => changeLanguage(e.target.value)}
            className="rounded-lg border border-border bg-surface px-3 py-2 text-sm"
          >
            <option value="en">English (en)</option>
            <option value="hi">हिन्दी (hi)</option>
            <option value="gu">ગુજરાતી (gu)</option>
          </select>
          <button
            onClick={toggleTheme}
            className="rounded-lg border border-border px-4 py-2 text-sm hover:bg-surface-muted"
          >
            {theme === "light" ? t("common.themeDark") : t("common.themeLight")}
          </button>
        </div>
      </div>

      <div className="card-surface space-y-3 p-5">
        <h2 className="text-sm font-semibold">{t("settings.security")}</h2>
        <input
          type="password"
          value={currentPassword}
          onChange={(e) => setCurrentPassword(e.target.value)}
          placeholder={t("settings.currentPassword")}
          className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        <input
          type="password"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          placeholder={t("settings.newPassword")}
          className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm"
        />
        {msg && <p className="text-xs text-text-secondary">{msg}</p>}
        <button
          disabled={!currentPassword || newPassword.length < 8 || pwMutation.isPending}
          onClick={() => pwMutation.mutate()}
          className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50"
        >
          {t("common.save")}
        </button>
      </div>
    </div>
  );
}
