import { createContext, useContext, useState, useMemo, useCallback, type ReactNode } from "react";
import { ApiClient, type AuthType } from "../api/client";

interface AuthState {
  apiKey: string | null;
  authType: AuthType;
  client: ApiClient | null;
  login: (key: string, authType: AuthType) => void;
  loginWithJwt: (jwt: string) => void;
  logout: () => void;
  isJwtAuth: boolean;
}

const JWT_STORAGE_KEY = "mnemosine_jwt";
const SESSION_KEY = "apiKey";
const SESSION_AUTH_TYPE = "authType";

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  // JWT auth (persistent, localStorage)
  const [jwt, setJwt] = useState<string | null>(
    () => localStorage.getItem(JWT_STORAGE_KEY),
  );

  // Legacy api_key / master_key auth (session, sessionStorage)
  const [apiKey, setApiKey] = useState<string | null>(
    () => sessionStorage.getItem(SESSION_KEY),
  );
  const [authType, setAuthType] = useState<AuthType>(
    () => (sessionStorage.getItem(SESSION_AUTH_TYPE) as AuthType) ?? "api_key",
  );

  // Active key and type: JWT takes priority over legacy
  const activeKey = jwt ?? apiKey;
  const activeAuthType: AuthType = jwt ? "jwt" : authType;

  const client = useMemo(
    () => (activeKey ? new ApiClient(activeKey, activeAuthType) : null),
    [activeKey, activeAuthType],
  );

  const loginWithJwt = useCallback((token: string) => {
    localStorage.setItem(JWT_STORAGE_KEY, token);
    setJwt(token);
  }, []);

  const login = useCallback((key: string, type: AuthType) => {
    sessionStorage.setItem(SESSION_KEY, key);
    sessionStorage.setItem(SESSION_AUTH_TYPE, type);
    setApiKey(key);
    setAuthType(type);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(JWT_STORAGE_KEY);
    sessionStorage.removeItem(SESSION_KEY);
    sessionStorage.removeItem(SESSION_AUTH_TYPE);
    setJwt(null);
    setApiKey(null);
    setAuthType("api_key");
  }, []);

  return (
    <AuthContext.Provider value={{
      apiKey: activeKey,
      authType: activeAuthType,
      client,
      login,
      loginWithJwt,
      logout,
      isJwtAuth: jwt !== null,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
