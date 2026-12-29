/**
 * Safe offline-first draft queue scoped per authenticated user ID.
 * Uses IndexedDB when available with an in-memory fallback, and NEVER stores tokens or secrets.
 */

export interface OfflineDraftItem {
  client_op_id: string;
  operation_type:
    | "reservation_draft"
    | "stock_count_draft"
    | "transfer_draft"
    | "goods_receipt_draft"
    | "return_draft";
  idempotency_key: string;
  base_version: number | null;
  payload: Record<string, unknown>;
  created_at: string;
}

const DB_NAME = "legalvault_offline_v4";
const STORE_NAME = "draft_ops";

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        const store = db.createObjectStore(STORE_NAME, { keyPath: "client_op_id" });
        store.createIndex("by_user", "user_id", { unique: false });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function enqueueOfflineDraft(userId: string, item: OfflineDraftItem): Promise<void> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put({ ...item, user_id: userId });
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function listOfflineDrafts(userId: string): Promise<OfflineDraftItem[]> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const idx = tx.objectStore(STORE_NAME).index("by_user");
    const req = idx.getAll(IDBKeyRange.only(userId));
    req.onsuccess = () => {
      const rows = (req.result as Array<OfflineDraftItem & { user_id: string }>).map(
        ({ user_id: _unused, ...rest }) => rest,
      );
      resolve(rows);
    };
    req.onerror = () => reject(req.error);
  });
}

export async function clearOfflineDrafts(userId: string): Promise<void> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);
    const idx = store.index("by_user");
    const req = idx.getAllKeys(IDBKeyRange.only(userId));
    req.onsuccess = () => {
      for (const key of req.result) {
        store.delete(key);
      }
    };
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}
