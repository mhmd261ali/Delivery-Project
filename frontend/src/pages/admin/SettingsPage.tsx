import { FormEvent, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { Button, Card, ErrorNote, Field, Input } from "../../components/ui";

export function SettingsPage() {
  const { settings, refreshSettings } = useAuth();
  const { t } = useTranslation();
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  if (!settings) return null;
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError(null);
    try {
      await api("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          company_name: form.get("company_name"),
          colors: {
            primary: form.get("primary"),
            navy: form.get("navy"),
            success: "#15803d",
            failed: "#b91c1c",
            on_the_way: "#c2410c",
            picked_up: "#1d4ed8",
            pending: "#6b7280",
          },
          map_center_lat: form.get("lat"),
          map_center_lng: form.get("lng"),
          map_zoom: Number(form.get("zoom")),
          timezone: "Asia/Beirut",
          navigation_url_template: form.get("navigation"),
        }),
      });
      await refreshSettings();
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings");
    }
  }
  return (
    <Card>
      <h1 className="mb-4 text-xl font-semibold">{t("settings")}</h1>
      <ErrorNote message={error} />
      {saved && <div className="mb-3 text-sm text-green-700">Saved</div>}
      <form onSubmit={save} className="grid max-w-xl gap-3">
        <Field label="Company name"><Input name="company_name" defaultValue={settings.company_name} required /></Field>
        <Field label="Primary color"><Input name="primary" defaultValue={settings.colors.primary || "#0f766e"} /></Field>
        <Field label="Navy"><Input name="navy" defaultValue={settings.colors.navy || "#0b1f3a"} /></Field>
        <Field label="Map latitude"><Input name="lat" defaultValue={settings.map.lat} /></Field>
        <Field label="Map longitude"><Input name="lng" defaultValue={settings.map.lng} /></Field>
        <Field label="Zoom"><Input name="zoom" type="number" defaultValue={settings.map.zoom} /></Field>
        <Field label="Navigation URL"><Input name="navigation" defaultValue={settings.navigation_url_template} /></Field>
        <p className="text-xs text-slate-500">Use {"{lat}"}, {"{lng}"} and {"{address}"}. Distance and travel time stay hidden unless a routing provider is added later.</p>
        <Button type="submit">{t("save")}</Button>
      </form>
      <form
        className="mt-4 flex items-center gap-2"
        onSubmit={async (event) => {
          event.preventDefault();
          const file = (event.currentTarget.elements.namedItem("logo") as HTMLInputElement).files?.[0];
          if (!file) return;
          const body = new FormData();
          body.set("file", file);
          await api("/api/v1/settings/logo", { method: "POST", body });
          await refreshSettings();
        }}
      >
        <input name="logo" type="file" accept="image/jpeg,image/png,image/webp" />
        <Button type="submit" variant="outline">Upload logo</Button>
      </form>
    </Card>
  );
}

export function LoginPage({ portal }: { portal: "admin" | "agent" }) {
  const { t } = useTranslation();
  const { login, settings } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const queryClient = useQueryClient();
  return (
    <div className="grid min-h-screen place-items-center bg-slate-100 p-4 dark:bg-slate-950">
      <Card className="w-full max-w-md">
        <div className="mb-4">
          <div className="text-sm text-slate-500">{portal === "admin" ? t("adminPortal") : t("agentPortal")}</div>
          <h1 className="text-2xl font-semibold">{settings?.company_name || t("brand")}</h1>
        </div>
        <ErrorNote message={error} />
        <form
          className="space-y-3"
          onSubmit={async (event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            try {
              const result = await login(String(form.get("identifier")), String(form.get("password")));
              if (result.account_status === "pending" || result.account_status === "rejected") {
                location.href = "/agent/pending";
                return;
              }
              location.href = result.user?.role === "admin" ? "/admin" : "/agent";
              void queryClient.invalidateQueries();
            } catch (err) {
              setError(err instanceof Error ? err.message : "Sign-in failed");
            }
          }}
        >
          <Field label={t("emailOrPhone")}><Input name="identifier" required /></Field>
          <Field label={t("password")}><Input name="password" type="password" required /></Field>
          <Button type="submit" className="w-full">{t("signIn")}</Button>
        </form>
        {portal === "agent" && <a className="mt-4 block text-sm text-brand" href="/agent/register">{t("register")}</a>}
        <a className="mt-2 block text-sm text-slate-500" href={portal === "admin" ? "/agent/login" : "/admin/login"}>{portal === "admin" ? t("agentPortal") : t("adminPortal")}</a>
      </Card>
    </div>
  );
}
