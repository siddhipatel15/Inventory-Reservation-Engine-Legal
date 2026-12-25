import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { getAccessToken } from "../api/client";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

/**
 * Connects to authenticated SSE stream and invalidates TanStack Query caches
 * on every domain event or reconnect (authoritative state always comes from REST).
 */
export function useEventStream(enabled: boolean): "connected" | "reconnecting" | "idle" {
  const [status, setStatus] = useState<"connected" | "reconnecting" | "idle">("idle");
  const queryClient = useQueryClient();

  useEffect(() => {
    if (!enabled) {
      setStatus("idle");
      return;
    }

    let source: EventSource | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;
    let cancelled = false;

    const invalidateAll = () => {
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
      void queryClient.invalidateQueries({ queryKey: ["reservations"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
      void queryClient.invalidateQueries({ queryKey: ["unreadCount"] });
    };

    const connect = () => {
      if (cancelled) return;
      const token = getAccessToken();
      if (!token) {
        setStatus("idle");
        return;
      }

      source = new EventSource(`${API_BASE}/events?access_token=${encodeURIComponent(token)}`);
      source.addEventListener("connected", () => {
        attempt = 0;
        setStatus("connected");
        invalidateAll();
      });

      const handleEvent = () => invalidateAll();
      [
        "inventory.stock_added",
        "inventory.stock_adjusted",
        "inventory.low_stock",
        "reservation.created",
        "reservation.confirmed",
        "reservation.cancelled",
        "reservation.expired",
        "reservation.extended",
      ].forEach((name) => source?.addEventListener(name, handleEvent));

      source.onerror = () => {
        source?.close();
        if (cancelled) return;
        setStatus("reconnecting");
        attempt += 1;
        const jitter = Math.random() * 500;
        const delay = Math.min(30000, 1000 * 2 ** Math.min(attempt, 5)) + jitter;
        reconnectTimer = window.setTimeout(connect, delay);
      };
    };

    connect();

    return () => {
      cancelled = true;
      source?.close();
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
    };
  }, [enabled, queryClient]);

  return status;
}
