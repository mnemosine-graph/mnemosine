import { createContext, useContext, useState, useMemo, type ReactNode } from "react";
import { ApiClient } from "../api/client";

interface AuthState {
  apiKey: string | null;
  client: ApiClient | null;
  login: (key: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [apiKey, setApiKey] = useState<string | null>(
    () => sessionStorage.getItem("apiKey"),
  );

  const client = useMemo(
    () => (apiKey ? new ApiClient(apiKey) : null),
    [apiKey],
  );

  const login = (key: string) => {
    sessionStorage.setItem("apiKey", key);
    setApiKey(key);
  };

  const logout = () => {
    sessionStorage.removeItem("apiKey");
    setApiKey(null);
  };

  return (
    <AuthContext.Provider value={{ apiKey, client, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
