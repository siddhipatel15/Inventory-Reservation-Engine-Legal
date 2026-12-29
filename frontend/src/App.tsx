import React from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useTranslation } from "react-i18next";

import { AppShell } from "./components/layout/AppShell";
import { useAuth } from "./providers/AuthProvider";
import type { UserRole } from "./types/api";

import AnalyticsPage from "./pages/Analytics";
import AuditLogsPage from "./pages/AuditLogs";
import CategoriesPage from "./pages/Categories";
import DashboardPage from "./pages/Dashboard";
import InventoryPage from "./pages/Inventory";
import LoginPage from "./pages/Login";
import NotificationsPage from "./pages/Notifications";
import OrdersPage from "./pages/Orders";
import ProductsPage from "./pages/Products";
import ReservationsPage from "./pages/Reservations";
import SettingsPage from "./pages/Settings";
import SuppliersPage from "./pages/Suppliers";
import TransactionsPage from "./pages/Transactions";
import UsersPage from "./pages/Users";
import {
  ApprovalsPage,
  PurchaseOrdersPage,
  ReconciliationPage,
  TransfersPage,
  WaitlistPage,
  WarehousesPage,
} from "./pages/v3/EnterpriseOps";
import {
  AiAssistantPage,
  AiForecastingPage,
  BarcodeScannerPage,
  ReportsPage,
  SmartReorderPage,
  SystemHealthPage,
} from "./pages/v3/IntelligenceAndAdmin";
import {
  AssetsPage,
  BudgetsPage,
  IntegrationsPage,
  OfflineSyncPage,
  ReturnsPage,
  SecurityOpsV4Page,
} from "./pages/v4/EnterpriseV4";
import { IntelligenceV4Page, WorkflowsV4Page } from "./pages/v4/IntelligenceV4";

const ProtectedRoute: React.FC<{ roles?: UserRole[]; children: React.ReactNode }> = ({
  roles,
  children,
}) => {
  const { user, loading } = useAuth();
  const { t } = useTranslation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-text-secondary">
        {t("common.loading")}
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) {
    return (
      <div className="card-surface p-8 text-center">
        <p className="text-sm font-medium text-danger">{t("common.accessDenied")}</p>
      </div>
    );
  }
  return <>{children}</>;
};

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppShell />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="warehouses" element={<WarehousesPage />} />
        <Route path="waitlist" element={<WaitlistPage />} />
        <Route path="transfers" element={<TransfersPage />} />
        <Route path="purchase-orders" element={<PurchaseOrdersPage />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="reconciliation" element={<ReconciliationPage />} />
        <Route path="barcodes" element={<BarcodeScannerPage />} />
        <Route path="forecasting" element={<AiForecastingPage />} />
        <Route path="reorder" element={<SmartReorderPage />} />
        <Route path="assistant" element={<AiAssistantPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="system-health" element={<SystemHealthPage />} />
        <Route path="budgets" element={<BudgetsPage />} />
        <Route path="assets" element={<AssetsPage />} />
        <Route path="returns" element={<ReturnsPage />} />
        <Route path="offline-sync" element={<OfflineSyncPage />} />
        <Route path="intelligence-v4" element={<IntelligenceV4Page />} />
        <Route path="workflows" element={<WorkflowsV4Page />} />
        <Route path="integrations" element={<IntegrationsPage />} />
        <Route path="security-v4" element={<SecurityOpsV4Page />} />
        <Route path="products" element={<ProductsPage />} />
        <Route
          path="categories"
          element={
            <ProtectedRoute roles={["ADMIN", "INVENTORY_MANAGER"]}>
              <CategoriesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="suppliers"
          element={
            <ProtectedRoute roles={["ADMIN", "INVENTORY_MANAGER"]}>
              <SuppliersPage />
            </ProtectedRoute>
          }
        />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="reservations" element={<ReservationsPage />} />
        <Route
          path="transactions"
          element={
            <ProtectedRoute roles={["ADMIN", "INVENTORY_MANAGER"]}>
              <TransactionsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="analytics"
          element={
            <ProtectedRoute roles={["ADMIN", "INVENTORY_MANAGER"]}>
              <AnalyticsPage />
            </ProtectedRoute>
          }
        />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route
          path="audit-logs"
          element={
            <ProtectedRoute roles={["ADMIN"]}>
              <AuditLogsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="users"
          element={
            <ProtectedRoute roles={["ADMIN"]}>
              <UsersPage />
            </ProtectedRoute>
          }
        />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
