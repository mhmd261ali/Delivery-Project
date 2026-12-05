import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, PublicSettings, refreshSession, SessionUser, setAccessToken } from "./api";
import { clearPrivateData } from "./offline";
import { applyLocale } from "./i18n";
import { readCookie } from "./utils";

type AuthState = {
  user: SessionUser | null;
  loading: boolean;
  settings: PublicSettings | null;
  login: (identifier: string, password: string) => Promise<{ account_status: string; user: SessionUser | null }>;
  logout: () => Promise<void>;
  refreshSettings: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

const fallbackSettings: PublicSettings = {
  company_name: "SwiftDeliver",
  logo_url: null,
  colors: { primary: "#0f766e", navy: "#0b1f3a" },
  map: { lat: 33.25389, lng: 35.27167, zoom: 14 },
  timezone: "Asia/Beirut",
  navigation_url_template: "https://www.google.com/maps/dir/?api=1&destination={lat},{lng}",
  tiles: { street: null, satellite: null },
  call_integration_configured: false,
};

function paint(settings: PublicSettings) {
  const root = document.documentElement;
  if (settings.colors?.primary) root.style.setProperty("--color-brand", settings.colors.primary);
  if (settings.colors?.navy) root.style.setProperty("--color-navy", settings.colors.navy);
  document.title = settings.company_name || "SwiftDeliver";
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [settings, setSettings] = useState<PublicSettings | null>(null);

  async function refreshSettings() {
    const next = await api<PublicSettings>("/api/v1/settings/public");
    setSettings(next);
    paint(next);
  }

  useEffect(() => {
    const theme = localStorage.getItem("theme");
    document.documentElement.classList.toggle("dark", theme === "dark");
    void (async () => {
      try {
        await refreshSettings();
      } catch {
        setSettings(fallbackSettings);
      }
      try {
        const session = await refreshSession();
        if (session) {
          setUser(session.user);
          if (session.user.locale) applyLocale(session.user.locale);
        }
      } catch {
        setAccessToken(null);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      settings,
      refreshSettings,
      async login(identifier, password) {
        const result = await api<{ access_token: string | null; account_status: string; user: SessionUser | null }>(
          "/api/v1/auth/login",
          { method: "POST", body: JSON.stringify({ identifier, password }) },
        );
        if (result.access_token && result.user) {
          setAccessToken(result.access_token);
          setUser(result.user);
          if (result.user.locale) applyLocale(result.user.locale);
        } else {
          setAccessToken(null);
          setUser(null);
        }
        return { account_status: result.account_status, user: result.user };
      },
      async logout() {
        try {
          await api("/api/v1/auth/logout", { method: "POST", headers: { "X-CSRF-Token": readCookie("csrf_token") } });
        } catch {
          /* local session is cleared either way */
        }
        setAccessToken(null);
        setUser(null);
        await clearPrivateData();
      },
    }),
    [user, loading, settings],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("AuthProvider is missing");
  return value;
}
