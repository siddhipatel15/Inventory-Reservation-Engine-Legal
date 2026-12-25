import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, setAccessToken } from "../api/client";
import type { TokenPayload, User, UserRole } from "../types/api";
import i18n from "../i18n";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  hasRole: (...roles: UserRole[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshProfile = useCallback(async () => {
    try {
      const res = await apiRequest<User>("/auth/me");
      setUser(res.data);
      if (!window.localStorage.getItem("ire_lang")) {
        void i18n.changeLanguage(res.data.preferred_language);
      }
    } catch {
      setUser(null);
      setAccessToken(null);
    }
  }, []);

  useEffect(() => {
    // Attempt silent cookie-based session restoration on mount.
    (async () => {
      try {
        const res = await apiRequest<TokenPayload>("/auth/refresh", {
          method: "POST",
          retryOn401: false,
        });
        setAccessToken(res.data.access_token);
        setUser(res.data.user);
      } catch {
        setUser(null);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiRequest<TokenPayload>("/auth/login", {
      method: "POST",
      body: { email, password },
      retryOn401: false,
    });
    setAccessToken(res.data.access_token);
    setUser(res.data.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST", retryOn401: false });
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  const hasRole = useCallback(
    (...roles: UserRole[]) => (user ? roles.includes(user.role) : false),
    [user],
  );

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshProfile, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
