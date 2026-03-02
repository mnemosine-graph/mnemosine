import { createContext, useContext, useState, useMemo, type ReactNode } from "react";
import { ApiClient, type AuthType } from "../api/client";

interface AuthState {
  apiKey: string | null;
  authType: AuthType;
  client: ApiClient | null;
  login: (key: string, authType: AuthType) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [apiKey, setApiKey] = useState<string | null>(
    () => sessionStorage.getItem("apiKey"),
  );
  const [authType, setAuthType] = useState<AuthType>(
    () => (sessionStorage.getItem("authType") as AuthType) ?? "api_key",
  );

  const client = useMemo(
    () => (apiKey ? new ApiClient(apiKey, authType) : null),
    [apiKey, authType],
  );

  const login = (key: string, type: AuthType) => {
    sessionStorage.setItem("apiKey", key);
    sessionStorage.setItem("authType", type);
    setApiKey(key);
    setAuthType(type);
  };

  const logout = () => {
    sessionStorage.removeItem("apiKey");
    sessionStorage.removeItem("authType");
    setApiKey(null);
    setAuthType("api_key");
  };

  return (
    <AuthContext.Provider value={{ apiKey, authType, client, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
