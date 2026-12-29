export type UserRole =
  | "SUPER_ADMIN"
  | "ADMIN"
  | "BRANCH_MANAGER"
  | "WAREHOUSE_MANAGER"
  | "PROCUREMENT_MANAGER"
  | "INVENTORY_MANAGER"
  | "INVENTORY_STAFF"
  | "AUDITOR"
  | "STAFF";

export interface ApiResponse<T> {
  success: boolean;
  code: string;
  message: string;
  data: T;
}

export interface ApiErrorBody {
  success: false;
  code: string;
  message: string;
  details: Record<string, unknown>;
  request_id?: string | null;
}

export interface PaginationMeta {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

export interface PaginatedData<T> {
  items: T[];
  pagination: PaginationMeta;
}

export interface User {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  preferred_language: "en" | "hi" | "gu";
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenPayload {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface InventoryItem {
  id: string;
  sku: string;
  name: string;
  description: string | null;
  category: string;
  category_id: string | null;
  supplier_id: string | null;
  unit: string;
  unit_price: string | null;
  low_stock_threshold: number;
  version: number;
  is_active: boolean;
  total_stock: number;
  reserved_stock: number;
  available_stock: number;
  stock_status: "IN_STOCK" | "LOW_STOCK" | "OUT_OF_STOCK";
  created_at: string;
  updated_at: string;
}

export interface InventoryTransaction {
  id: string;
  product_id: string;
  reservation_id: string | null;
  order_id: string | null;
  transaction_type: string;
  quantity: number;
  total_quantity_before: number;
  total_quantity_after: number;
  reserved_quantity_before: number;
  reserved_quantity_after: number;
  performed_by: string | null;
  reason: string | null;
  created_at: string;
}

export interface Category {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface OrderItem {
  id: string;
  product_id: string;
  requested_quantity: number;
  unit_price: string | null;
  created_at: string;
}

export interface Order {
  id: string;
  order_reference: string;
  employee_reference: string;
  created_by: string | null;
  department: string | null;
  notes: string | null;
  status: string;
  items: OrderItem[];
  created_at: string;
  updated_at: string;
}

export interface Reservation {
  id: string;
  reservation_id: string;
  reservation_reference: string | null;
  order_id: string;
  inventory_id: string;
  requested_quantity: number | null;
  quantity: number;
  unfulfilled_quantity: number;
  status: "ACTIVE" | "CONFIRMED" | "CANCELLED" | "EXPIRED";
  idempotency_key: string;
  extension_count: number;
  created_by: string | null;
  expires_at: string;
  confirmed_at: string | null;
  cancelled_at: string | null;
  expired_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  notification_type: string;
  message_key: string;
  message_parameters: Record<string, unknown>;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface AuditLog {
  id: string;
  actor_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  request_id: string | null;
  sanitized_metadata: Record<string, unknown>;
  created_at: string;
}

export interface AnalyticsOverview {
  window_days: number;
  total_products: number;
  total_inventory_quantity: number;
  available_stock: number;
  reserved_stock: number;
  inventory_utilization_percent: number;
  low_stock_products: number;
  out_of_stock_products: number;
  pending_reservations: number;
  confirmed_reservations: number;
  cancelled_reservations: number;
  expired_reservations: number;
  total_reservations: number;
  reservation_confirmation_rate: number;
  reservation_expiry_rate: number;
  reservation_cancellation_rate: number;
  inventory_by_category: Array<{
    category: string;
    product_count: number;
    total_stock: number;
    reserved_stock: number;
    available_stock: number;
  }>;
  department_usage: Array<{ department: string; order_count: number }>;
}
