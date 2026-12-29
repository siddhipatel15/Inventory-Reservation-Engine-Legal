import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { apiRequest, newIdempotencyKey } from "../../api/client";
import { StatusBadge } from "../../components/ui/StatusBadge";
import type { InventoryItem, PaginatedData, Supplier } from "../../types/api";

export function WarehousesPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [branchCode, setBranchCode] = useState("");
  const [branchName, setBranchName] = useState("");
  const [whCode, setWhCode] = useState("");
  const [whName, setWhName] = useState("");
  const [branchId, setBranchId] = useState("");

  const { data: branches } = useQuery({
    queryKey: ["branches"],
    queryFn: () => apiRequest<Array<{ id: string; code: string; name: string; city: string | null }>>("/branches"),
  });
  const { data: warehouses } = useQuery({
    queryKey: ["warehouses"],
    queryFn: () =>
      apiRequest<Array<{ id: string; code: string; name: string; location: string | null; is_active: boolean }>>(
        "/warehouses?include_inactive=true",
      ),
  });

  const addBranch = useMutation({
    mutationFn: () =>
      apiRequest("/branches", { method: "POST", body: { code: branchCode, name: branchName } }),
    onSuccess: () => {
      setBranchCode("");
      setBranchName("");
      void qc.invalidateQueries({ queryKey: ["branches"] });
    },
  });

  const addWarehouse = useMutation({
    mutationFn: () =>
      apiRequest("/warehouses", {
        method: "POST",
        body: { branch_id: branchId || branches?.data[0]?.id, code: whCode, name: whName },
      }),
    onSuccess: () => {
      setWhCode("");
      setWhName("");
      void qc.invalidateQueries({ queryKey: ["warehouses"] });
    },
  });

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">{t("v3.warehouses")}</h1>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="card-surface space-y-3 p-4">
          <h2 className="text-sm font-semibold">{t("v3.branches")}</h2>
          <div className="flex gap-2">
            <input value={branchCode} onChange={(e) => setBranchCode(e.target.value)} placeholder="Code" className="w-28 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
            <input value={branchName} onChange={(e) => setBranchName(e.target.value)} placeholder={t("inventory.name")} className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
            <button disabled={!branchCode || !branchName} onClick={() => addBranch.mutate()} className="rounded-lg bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50">{t("common.create")}</button>
          </div>
          <div className="divide-y divide-border text-sm">
            {branches?.data.map((b) => (
              <div key={b.id} className="flex justify-between py-2">
                <span className="font-medium">{b.name}</span>
                <span className="font-mono text-xs text-text-secondary">{b.code}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card-surface space-y-3 p-4">
          <h2 className="text-sm font-semibold">{t("v3.warehouses")}</h2>
          <div className="flex flex-wrap gap-2">
            <select value={branchId} onChange={(e) => setBranchId(e.target.value)} className="rounded-lg border border-border bg-surface px-2 py-2 text-xs">
              {branches?.data.map((b) => <option key={b.id} value={b.id}>{b.code}</option>)}
            </select>
            <input value={whCode} onChange={(e) => setWhCode(e.target.value)} placeholder="WH Code" className="w-28 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
            <input value={whName} onChange={(e) => setWhName(e.target.value)} placeholder={t("inventory.name")} className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
            <button disabled={!whCode || !whName} onClick={() => addWarehouse.mutate()} className="rounded-lg bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50">{t("common.create")}</button>
          </div>
          <div className="divide-y divide-border text-sm">
            {warehouses?.data.map((w) => (
              <div key={w.id} className="flex items-center justify-between py-2">
                <div>
                  <p className="font-medium">{w.name}</p>
                  <p className="font-mono text-xs text-text-secondary">{w.code}</p>
                </div>
                <StatusBadge status={w.is_active ? "ACTIVE" : "CANCELLED"} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function TransfersPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [src, setSrc] = useState("");
  const [dst, setDst] = useState("");
  const [prodId, setProdId] = useState("");
  const [qty, setQty] = useState("5");

  const { data: warehouses } = useQuery({
    queryKey: ["warehouses"],
    queryFn: () => apiRequest<Array<{ id: string; code: string; name: string }>>("/warehouses"),
  });
  const { data: products } = useQuery({
    queryKey: ["inventory", "select"],
    queryFn: () => apiRequest<PaginatedData<InventoryItem>>("/inventory?page=1&page_size=100"),
  });
  const { data: transfers } = useQuery({
    queryKey: ["transfers"],
    queryFn: () =>
      apiRequest<Array<{ id: string; transfer_reference: string; status: string; created_at: string }>>("/transfers"),
  });

  const create = useMutation({
    mutationFn: () =>
      apiRequest("/transfers", {
        method: "POST",
        body: {
          source_warehouse_id: src,
          destination_warehouse_id: dst,
          items: [{ product_id: prodId, quantity: Number(qty) }],
        },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["transfers"] }),
  });

  const step = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "submit" | "approve" | "dispatch" | "receive" }) =>
      apiRequest(`/transfers/${id}/${action}`, {
        method: "POST",
        body: action === "receive" ? { received_quantities: {} } : undefined,
        idempotencyKey: action === "receive" ? newIdempotencyKey("trf") : undefined,
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["transfers"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.transfers")}</h1>
      <div className="card-surface grid grid-cols-1 gap-3 p-4 sm:grid-cols-5">
        <select value={src} onChange={(e) => setSrc(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <option value="">Source WH</option>
          {warehouses?.data.map((w) => <option key={w.id} value={w.id}>{w.code}</option>)}
        </select>
        <select value={dst} onChange={(e) => setDst(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <option value="">Dest WH</option>
          {warehouses?.data.map((w) => <option key={w.id} value={w.id}>{w.code}</option>)}
        </select>
        <select value={prodId} onChange={(e) => setProdId(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <option value="">{t("reservations.product")}</option>
          {products?.data.items.map((p) => <option key={p.id} value={p.id}>{p.sku}</option>)}
        </select>
        <input type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
        <button disabled={!src || !dst || !prodId} onClick={() => create.mutate()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50">{t("common.create")}</button>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("reservations.reference")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("common.actions")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {transfers?.data.map((tr) => (
              <tr key={tr.id}>
                <td className="px-4 py-3 font-mono text-xs">{tr.transfer_reference}</td>
                <td className="px-4 py-3"><StatusBadge status={tr.status} /></td>
                <td className="px-4 py-3 flex gap-1.5">
                  {tr.status === "DRAFT" && <button onClick={() => step.mutate({ id: tr.id, action: "submit" })} className="rounded border border-border px-2 py-1 text-xs">{t("v3.submit")}</button>}
                  {tr.status === "PENDING_APPROVAL" && <button onClick={() => step.mutate({ id: tr.id, action: "approve" })} className="rounded border border-border px-2 py-1 text-xs">{t("v3.approve")}</button>}
                  {tr.status === "APPROVED" && <button onClick={() => step.mutate({ id: tr.id, action: "dispatch" })} className="rounded border border-border px-2 py-1 text-xs">{t("v3.dispatch")}</button>}
                  {(tr.status === "DISPATCHED" || tr.status === "IN_TRANSIT") && <button onClick={() => step.mutate({ id: tr.id, action: "receive" })} className="rounded border border-border px-2 py-1 text-xs">{t("v3.receive")}</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function PurchaseOrdersPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [supplierId, setSupplierId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("10");
  const [price, setPrice] = useState("25.00");

  const { data: suppliers } = useQuery({ queryKey: ["suppliers"], queryFn: () => apiRequest<Supplier[]>("/suppliers") });
  const { data: warehouses } = useQuery({ queryKey: ["warehouses"], queryFn: () => apiRequest<Array<{ id: string; code: string }>>("/warehouses") });
  const { data: products } = useQuery({ queryKey: ["inventory", "select"], queryFn: () => apiRequest<PaginatedData<InventoryItem>>("/inventory?page=1&page_size=100") });
  const { data: pos } = useQuery({
    queryKey: ["purchaseOrders"],
    queryFn: () => apiRequest<Array<{ id: string; po_reference: string; status: string; total_amount: string; currency: string }>>("/purchase-orders"),
  });

  const create = useMutation({
    mutationFn: () =>
      apiRequest("/purchase-orders", {
        method: "POST",
        body: {
          supplier_id: supplierId,
          warehouse_id: warehouseId,
          items: [{ product_id: productId, ordered_quantity: Number(qty), unit_price: price }],
          tax_rate_percent: "10.00",
        },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["purchaseOrders"] }),
  });

  const act = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "submit" | "approve" | "order" }) =>
      apiRequest(`/purchase-orders/${id}/${action}`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["purchaseOrders"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.purchaseOrders")}</h1>
      <div className="card-surface grid grid-cols-1 gap-2 p-4 sm:grid-cols-6">
        <select value={supplierId} onChange={(e) => setSupplierId(e.target.value)} className="rounded-lg border border-border bg-surface px-2 py-2 text-xs">
          <option value="">{t("inventory.supplier")}</option>
          {suppliers?.data.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select value={warehouseId} onChange={(e) => setWarehouseId(e.target.value)} className="rounded-lg border border-border bg-surface px-2 py-2 text-xs">
          <option value="">{t("v3.warehouses")}</option>
          {warehouses?.data.map((w) => <option key={w.id} value={w.id}>{w.code}</option>)}
        </select>
        <select value={productId} onChange={(e) => setProductId(e.target.value)} className="rounded-lg border border-border bg-surface px-2 py-2 text-xs">
          <option value="">{t("reservations.product")}</option>
          {products?.data.items.map((p) => <option key={p.id} value={p.id}>{p.sku}</option>)}
        </select>
        <input type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-xs" />
        <input value={price} onChange={(e) => setPrice(e.target.value)} placeholder="Unit Price" className="rounded-lg border border-border bg-surface px-3 py-2 text-xs" />
        <button disabled={!supplierId || !warehouseId || !productId} onClick={() => create.mutate()} className="rounded-lg bg-primary px-3 py-2 text-xs font-medium text-white disabled:opacity-50">{t("common.create")}</button>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("reservations.reference")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3 text-right">{t("inventory.total")}</th>
              <th className="px-4 py-3">{t("common.actions")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {pos?.data.map((p) => (
              <tr key={p.id}>
                <td className="px-4 py-3 font-mono text-xs">{p.po_reference}</td>
                <td className="px-4 py-3"><StatusBadge status={p.status} /></td>
                <td className="px-4 py-3 text-right font-mono text-xs">{p.currency} {p.total_amount}</td>
                <td className="px-4 py-3 flex gap-1.5">
                  {p.status === "DRAFT" && <button onClick={() => act.mutate({ id: p.id, action: "submit" })} className="rounded border border-border px-2 py-1 text-xs">{t("v3.submit")}</button>}
                  {p.status === "PENDING_APPROVAL" && <button onClick={() => act.mutate({ id: p.id, action: "approve" })} className="rounded border border-border px-2 py-1 text-xs">{t("v3.approve")}</button>}
                  {p.status === "APPROVED" && <button onClick={() => act.mutate({ id: p.id, action: "order" })} className="rounded border border-border px-2 py-1 text-xs">Order</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function WaitlistPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState("2");
  const [priority, setPriority] = useState("3");
  const { data: products } = useQuery({ queryKey: ["inventory", "select"], queryFn: () => apiRequest<PaginatedData<InventoryItem>>("/inventory?page=1&page_size=100") });
  const { data: list } = useQuery({
    queryKey: ["waitlist"],
    queryFn: () => apiRequest<Array<{ id: string; product_id: string; requested_quantity: number; priority: number; status: string }>>("/waitlist"),
  });
  const join = useMutation({
    mutationFn: () => apiRequest("/waitlist", { method: "POST", body: { product_id: productId, requested_quantity: Number(qty), priority: Number(priority) } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["waitlist"] }),
  });
  const cancel = useMutation({
    mutationFn: (id: string) => apiRequest(`/waitlist/${id}/cancel`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["waitlist"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.waitlist")}</h1>
      <div className="card-surface flex flex-wrap gap-2 p-4">
        <select value={productId} onChange={(e) => setProductId(e.target.value)} className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <option value="">{t("reservations.product")}</option>
          {products?.data.items.map((p) => <option key={p.id} value={p.id}>{p.sku} — {p.name}</option>)}
        </select>
        <input type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} className="w-24 rounded-lg border border-border bg-surface px-3 py-2 text-sm" />
        <select value={priority} onChange={(e) => setPriority(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          {[1, 2, 3, 4, 5].map((p) => <option key={p} value={p}>P{p}</option>)}
        </select>
        <button disabled={!productId} onClick={() => join.mutate()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50">{t("common.create")}</button>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("reservations.product")}</th>
              <th className="px-4 py-3">{t("reservations.quantity")}</th>
              <th className="px-4 py-3">Priority</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("common.actions")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {list?.data.map((w) => (
              <tr key={w.id}>
                <td className="px-4 py-3 font-mono text-xs">{w.product_id.slice(0, 8)}</td>
                <td className="px-4 py-3">{w.requested_quantity}</td>
                <td className="px-4 py-3">P{w.priority}</td>
                <td className="px-4 py-3"><StatusBadge status={w.status} /></td>
                <td className="px-4 py-3">
                  {w.status === "WAITING" && <button onClick={() => cancel.mutate(w.id)} className="rounded border border-danger/40 px-2 py-1 text-xs text-danger">{t("common.cancel")}</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ApprovalsPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["approvals"],
    queryFn: () => apiRequest<Array<{ id: string; resource_type: string; resource_id: string; status: string; reason: string | null }>>("/approvals"),
  });
  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      apiRequest(`/approvals/${id}/decide`, { method: "POST", body: { approve } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["approvals"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.approvals")}</h1>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("audit.resource")}</th>
              <th className="px-4 py-3">{t("common.reason")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("common.actions")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {data?.data.map((a) => (
              <tr key={a.id}>
                <td className="px-4 py-3 font-mono text-xs">{a.resource_type}:{a.resource_id.slice(0, 8)}</td>
                <td className="px-4 py-3 text-xs">{a.reason || "—"}</td>
                <td className="px-4 py-3"><StatusBadge status={a.status} /></td>
                <td className="px-4 py-3 flex gap-1.5">
                  {a.status === "PENDING" && (
                    <>
                      <button onClick={() => decide.mutate({ id: a.id, approve: true })} className="rounded border border-emerald-500/40 px-2 py-1 text-xs text-emerald-700 dark:text-emerald-300">{t("v3.approve")}</button>
                      <button onClick={() => decide.mutate({ id: a.id, approve: false })} className="rounded border border-danger/40 px-2 py-1 text-xs text-danger">{t("v3.reject")}</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ReconciliationPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [whId, setWhId] = useState("");
  const { data: warehouses } = useQuery({ queryKey: ["warehouses"], queryFn: () => apiRequest<Array<{ id: string; code: string }>>("/warehouses") });
  const { data: sessions } = useQuery({
    queryKey: ["reconciliationSessions"],
    queryFn: () => apiRequest<Array<{ id: string; session_reference: string; status: string; created_at: string }>>("/reconciliation/sessions"),
  });
  const create = useMutation({
    mutationFn: () => apiRequest("/reconciliation/sessions", { method: "POST", body: { warehouse_id: whId || warehouses?.data[0]?.id } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["reconciliationSessions"] }),
  });

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("v3.reconciliation")}</h1>
      <div className="card-surface flex gap-2 p-4">
        <select value={whId} onChange={(e) => setWhId(e.target.value)} className="rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          {warehouses?.data.map((w) => <option key={w.id} value={w.id}>{w.code}</option>)}
        </select>
        <button disabled={!warehouses?.data.length} onClick={() => create.mutate()} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-white disabled:opacity-50">{t("common.create")}</button>
      </div>
      <div className="card-surface overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-surface-muted text-xs text-text-secondary">
            <tr>
              <th className="px-4 py-3">{t("reservations.reference")}</th>
              <th className="px-4 py-3">{t("common.status")}</th>
              <th className="px-4 py-3">{t("common.createdAt")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {sessions?.data.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3 font-mono text-xs">{s.session_reference}</td>
                <td className="px-4 py-3"><StatusBadge status={s.status} /></td>
                <td className="px-4 py-3 text-xs text-text-secondary">{new Date(s.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
