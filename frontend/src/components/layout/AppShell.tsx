import React, { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import {
  BarChart3,
  Bell,
  Boxes,
  Clock,
  FileClock,
  FolderKanban,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Package,
  Scale,
  Settings,
  ShieldCheck,
  ShoppingCart,
  Sun,
  Truck,
  Users,
  X,
} from "lucide-react";
import { apiRequest } from "../../api/client";
import { useEventStream } from "../../hooks/useEventStream";
import { useAuth } from "../../providers/AuthProvider";
import { useTheme } from "../../providers/ThemeProvider";
import type { UserRole } from "../../types/api";

interface NavItem {
  to: string;
  labelKey: string;
  icon: React.ComponentType<{ className?: string }>;
  roles?: UserRole[];
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", labelKey: "nav.overview", icon: LayoutDashboard },
  { to: "/inventory", labelKey: "nav.inventory", icon: Boxes },
  { to: "/warehouses", labelKey: "v3.warehouses", icon: Package },
  { to: "/products", labelKey: "nav.products", icon: Package },
  { to: "/categories", labelKey: "nav.categories", icon: FolderKanban, roles: ["SUPER_ADMIN", "ADMIN", "INVENTORY_MANAGER", "BRANCH_MANAGER", "WAREHOUSE_MANAGER"] },
  { to: "/suppliers", labelKey: "nav.suppliers", icon: Truck, roles: ["SUPER_ADMIN", "ADMIN", "INVENTORY_MANAGER", "PROCUREMENT_MANAGER"] },
  { to: "/orders", labelKey: "nav.orders", icon: ShoppingCart },
  { to: "/reservations", labelKey: "nav.reservations", icon: Clock },
  { to: "/waitlist", labelKey: "v3.waitlist", icon: Clock },
  { to: "/transfers", labelKey: "v3.transfers", icon: Truck },
  { to: "/purchase-orders", labelKey: "v3.purchaseOrders", icon: ShoppingCart, roles: ["SUPER_ADMIN", "ADMIN", "PROCUREMENT_MANAGER", "BRANCH_MANAGER", "INVENTORY_MANAGER"] },
  { to: "/approvals", labelKey: "v3.approvals", icon: ShieldCheck },
  { to: "/reconciliation", labelKey: "v3.reconciliation", icon: FileClock, roles: ["SUPER_ADMIN", "ADMIN", "BRANCH_MANAGER", "WAREHOUSE_MANAGER"] },
  { to: "/barcodes", labelKey: "v3.barcodes", icon: Package },
  { to: "/forecasting", labelKey: "v3.forecasting", icon: BarChart3 },
  { to: "/reorder", labelKey: "v3.reorder", icon: BarChart3 },
  { to: "/assistant", labelKey: "v3.assistant", icon: Globe },
  { to: "/reports", labelKey: "v3.reports", icon: FileClock },
  { to: "/transactions", labelKey: "nav.transactions", icon: FileClock, roles: ["SUPER_ADMIN", "ADMIN", "INVENTORY_MANAGER", "AUDITOR"] },
  { to: "/analytics", labelKey: "nav.analytics", icon: BarChart3, roles: ["SUPER_ADMIN", "ADMIN", "INVENTORY_MANAGER", "AUDITOR"] },
  { to: "/notifications", labelKey: "nav.notifications", icon: Bell },
  { to: "/audit-logs", labelKey: "nav.auditLogs", icon: ShieldCheck, roles: ["SUPER_ADMIN", "ADMIN", "AUDITOR"] },
  { to: "/users", labelKey: "nav.users", icon: Users, roles: ["SUPER_ADMIN", "ADMIN"] },
  { to: "/system-health", labelKey: "v3.systemHealth", icon: ShieldCheck, roles: ["SUPER_ADMIN", "ADMIN"] },
  { to: "/budgets", labelKey: "v4.budgets", icon: Scale, roles: ["SUPER_ADMIN", "ADMIN", "PROCUREMENT_MANAGER", "BRANCH_MANAGER"] },
  { to: "/assets", labelKey: "v4.assets", icon: Package },
  { to: "/returns", labelKey: "v4.returns", icon: Truck },
  { to: "/offline-sync", labelKey: "v4.offlineSync", icon: Clock },
  { to: "/intelligence-v4", labelKey: "v4.digitalTwin", icon: BarChart3, roles: ["SUPER_ADMIN", "ADMIN", "INVENTORY_MANAGER", "BRANCH_MANAGER"] },
  { to: "/workflows", labelKey: "v4.workflows", icon: FolderKanban, roles: ["SUPER_ADMIN", "ADMIN"] },
  { to: "/integrations", labelKey: "v4.integrations", icon: Globe, roles: ["SUPER_ADMIN", "ADMIN"] },
  { to: "/security-v4", labelKey: "v4.auditIntegrity", icon: ShieldCheck, roles: ["SUPER_ADMIN", "ADMIN", "AUDITOR"] },
  { to: "/settings", labelKey: "nav.settings", icon: Settings },
];

export const AppShell: React.FC = () => {
  const { t, i18n } = useTranslation();
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const sseStatus = useEventStream(Boolean(user));
  const { data: unreadData } = useQuery({
    queryKey: ["unreadCount"],
    queryFn: () => apiRequest<{ unread_count: number }>("/notifications/unread-count"),
    enabled: Boolean(user),
    refetchInterval: 60000,
  });

  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.roles || (user && item.roles.includes(user.role)),
  );

  const changeLanguage = (lng: string) => {
    void i18n.changeLanguage(lng);
    window.localStorage.setItem("ire_lang", lng);
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const unread = unreadData?.data.unread_count ?? 0;

  return (
    <div className="flex min-h-screen bg-background text-text-primary">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 backdrop-blur-sm lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-border bg-surface transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-border px-5">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-white">
              <Scale className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">{t("app.title")}</p>
              <p className="text-[11px] text-text-secondary">{t("app.subtitle")}</p>
            </div>
          </Link>
          <button
            className="rounded-md p-1 text-text-secondary hover:bg-surface-muted lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label={t("common.close")}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {visibleItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-primary/10 text-primary"
                      : "text-text-secondary hover:bg-surface-muted hover:text-text-primary"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{t(item.labelKey)}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-border p-4">
          <div className="mb-3 flex items-center justify-between text-xs text-text-secondary">
            <span className="truncate font-medium text-text-primary">{user?.full_name}</span>
            <span className="rounded bg-surface-muted px-1.5 py-0.5 text-[10px]">
              {user ? t(`roles.${user.role}`) : ""}
            </span>
          </div>
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-medium text-text-secondary transition hover:bg-surface-muted hover:text-danger"
          >
            <LogOut className="h-3.5 w-3.5" />
            {t("nav.logout")}
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-border bg-surface/90 px-4 backdrop-blur lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="rounded-md p-2 text-text-secondary hover:bg-surface-muted lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Toggle navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span
              className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium sm:inline-flex ${
                sseStatus === "connected"
                  ? "border-emerald-500/20 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "border-amber-500/20 bg-amber-500/10 text-amber-700 dark:text-amber-300"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  sseStatus === "connected" ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              {sseStatus === "connected" ? t("app.liveConnected") : t("app.liveReconnecting")}
            </span>
          </div>

          <div className="flex items-center gap-2">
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
              className="rounded-lg border border-border p-2 text-text-secondary transition hover:bg-surface-muted"
            >
              {theme === "light" ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
            </button>

            <Link
              to="/notifications"
              className="relative rounded-lg border border-border p-2 text-text-secondary transition hover:bg-surface-muted"
              aria-label={t("nav.notifications")}
            >
              <Bell className="h-4 w-4" />
              {unread > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-danger px-1 text-[10px] font-bold text-white">
                  {unread > 99 ? "99+" : unread}
                </span>
              )}
            </Link>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
