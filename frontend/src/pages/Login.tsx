import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Globe, Moon, Scale, Sun } from "lucide-react";

import { ApiClientError } from "../api/client";
import { useAuth } from "../providers/AuthProvider";
import { useTheme } from "../providers/ThemeProvider";

export default function LoginPage() {
  const { t, i18n } = useTranslation();
  const { login } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [serverError, setServerError] = useState<string | null>(null);

  const schema = z.object({
    email: z.string().email(t("auth.invalidEmail")),
    password: z.string().min(1, t("auth.passwordRequired")),
  });
  type FormValues = z.infer<typeof schema>;

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  const onSubmit = async (values: FormValues) => {
    setServerError(null);
    try {
      await login(values.email, values.password);
      navigate("/");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.message);
      } else {
        setServerError(t("common.error"));
      }
    }
  };

  const changeLanguage = (lng: string) => {
    void i18n.changeLanguage(lng);
    window.localStorage.setItem("ire_lang", lng);
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background px-4">
      <div className="fixed right-4 top-4 flex items-center gap-2">
        <div className="flex items-center gap-1 rounded-lg border border-border bg-surface px-2 py-1">
          <Globe className="h-3.5 w-3.5 text-text-secondary" />
          <select
            value={i18n.language}
            onChange={(e) => changeLanguage(e.target.value)}
            aria-label={t("common.language")}
            className="bg-transparent text-xs font-medium outline-none"
          >
            <option value="en">EN</option>
            <option value="hi">हिं</option>
            <option value="gu">ગુ</option>
          </select>
        </div>
        <button
          onClick={toggleTheme}
          aria-label={theme === "light" ? t("common.themeDark") : t("common.themeLight")}
          className="rounded-lg border border-border bg-surface p-2 text-text-secondary hover:bg-surface-muted"
        >
          {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
        </button>
      </div>

      <div className="card-surface w-full max-w-md p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-white">
            <Scale className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-text-primary">{t("auth.signInTitle")}</h1>
            <p className="text-xs text-text-secondary">{t("auth.signInSubtitle")}</p>
          </div>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div>
            <label className="mb-1 block text-xs font-medium text-text-secondary" htmlFor="email">
              {t("auth.email")}
            </label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              {...register("email")}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-primary"
            />
            {errors.email && <p className="mt-1 text-xs text-danger">{errors.email.message}</p>}
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-text-secondary" htmlFor="password">
              {t("auth.password")}
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              {...register("password")}
              className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm outline-none focus:border-primary"
            />
            {errors.password && (
              <p className="mt-1 text-xs text-danger">{errors.password.message}</p>
            )}
          </div>

          {serverError && (
            <div className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-xs text-danger">
              {serverError}
            </div>
          )}

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-white transition hover:bg-primary-hover disabled:opacity-60"
          >
            {isSubmitting ? t("auth.signingIn") : t("auth.signInButton")}
          </button>
        </form>
      </div>
    </div>
  );
}
