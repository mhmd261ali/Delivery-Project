import { FormEvent, useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Menu, Moon, Search, Sun, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { applyLocale } from "../../lib/i18n";
import { cn } from "../../lib/utils";

const links = [
  ["/admin", "dashboard"],
  ["/admin/map", "map"],
  ["/admin/orders", "orders"],
  ["/admin/register", "registerOrder"],
  ["/admin/agents", "agents"],
  ["/admin/income", "income"],
  ["/admin/payroll", "payroll"],
  ["/admin/outcome", "outcome"],
];

export function AdminLayout() {
  const { t, i18n } = useTranslation();
  const { user, settings, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(localStorage.getItem("sidebar") === "collapsed");
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notesOpen, setNotesOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const dark = document.documentElement.classList.contains("dark");

  const notifications = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<{ unread: number; items: { id: string; title: string; body: string; read_at: string | null }[] }>("/api/v1/notifications"),
  });
  const results = useQuery({
    queryKey: ["search", query],
    enabled: query.trim().length >= 2,
    queryFn: () =>
      api<{
        orders: { id: string; reference: string; customer_name: string | null; status: string }[];
        customers: { id: string; name: string | null; phone: string }[];
        agents: { id: string; name: string; phone: string }[];
      }>(`/api/v1/search?q=${encodeURIComponent(query.trim())}`),
  });

  useEffect(() => {
    let socket: WebSocket | null = null;
    let timer: number | undefined;
    let stopped = false;
    const connect = async () => {
      try {
        const ticket = await api<{ ticket: string }>("/api/v1/auth/ws-ticket", { method: "POST" });
        if (stopped) return;
        const protocol = location.protocol === "https:" ? "wss" : "ws";
        socket = new WebSocket(`${protocol}://${location.host}/api/v1/ws?ticket=${encodeURIComponent(ticket.ticket)}`);
        socket.onmessage = () => {
          void queryClient.invalidateQueries();
        };
        socket.onclose = () => {
          if (!stopped) timer = window.setTimeout(() => void connect(), 4000);
        };
      } catch {
        if (!stopped) timer = window.setTimeout(() => void connect(), 6000);
      }
    };
    void connect();
    return () => {
      stopped = true;
      if (timer) window.clearTimeout(timer);
      socket?.close();
    };
  }, [queryClient]);

  function toggleTheme() {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("theme", next ? "dark" : "light");
  }

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    setSearchOpen(true);
  }

  const nav = (
    <div className="flex h-full flex-col bg-navy text-slate-100">
      <div className="flex items-center gap-3 px-4 py-4">
        {settings?.logo_url ? <img src={settings.logo_url} alt="" className="h-9 w-9 rounded-lg object-cover" /> : <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand text-sm font-semibold">SD</div>}
        {!collapsed && <div className="min-w-0"><div className="truncate font-semibold">{settings?.company_name || t("brand")}</div><div className="text-xs text-slate-400">{t("adminPortal")}</div></div>}
      </div>
      <nav className="flex-1 space-y-1 px-2">
        {links.map(([href, key]) => (
          <NavLink
            key={href}
            to={href}
            end={href === "/admin"}
            onClick={() => setOpen(false)}
            className={({ isActive }) => cn("block rounded-lg px-3 py-2 text-sm", isActive ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5")}
          >
            {collapsed ? t(key).slice(0, 1) : t(key)}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-1 px-2 pb-4">
        <NavLink to="/admin/settings" onClick={() => setOpen(false)} className="block rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-white/5">
          {collapsed ? "S" : t("settings")}
        </NavLink>
        <button
          className="block w-full rounded-lg px-3 py-2 text-start text-sm text-slate-300 hover:bg-white/5"
          onClick={() => void logout().then(() => navigate("/admin/login"))}
        >
          {collapsed ? "↩" : t("signOut")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen md:flex">
      <aside className={cn("hidden md:block", collapsed ? "w-16" : "w-64")}>{nav}</aside>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden">
          <button className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <div className="relative h-full w-72">{nav}</div>
        </div>
      )}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 flex items-center gap-2 border-b border-slate-200 bg-white/95 px-3 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
          <button className="rounded-lg p-2 md:hidden" onClick={() => setOpen(true)} aria-label="Menu"><Menu size={18} /></button>
          <button className="hidden rounded-lg p-2 md:inline" onClick={() => { const next = !collapsed; setCollapsed(next); localStorage.setItem("sidebar", next ? "collapsed" : "open"); }} aria-label="Collapse">{collapsed ? <Menu size={18} /> : <X size={18} />}</button>
          <form onSubmit={onSearch} className="relative min-w-0 flex-1">
            <Search size={16} className="pointer-events-none absolute start-3 top-2.5 text-slate-400" />
            <input value={query} onChange={(event) => { setQuery(event.target.value); setSearchOpen(true); }} onFocus={() => setSearchOpen(true)} placeholder={t("search")} className="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 ps-9 pe-3 text-sm dark:border-slate-700 dark:bg-slate-900" />
            {searchOpen && query.trim().length >= 2 && results.data && (
              <div className="absolute z-20 mt-1 max-h-80 w-full overflow-auto rounded-lg border border-slate-200 bg-white p-2 text-sm shadow dark:border-slate-700 dark:bg-slate-900">
                {results.data.orders.map((order) => (
                  <button key={order.id} className="block w-full rounded px-2 py-1 text-start hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => { setSearchOpen(false); navigate(`/admin/orders/${order.id}`); }}>{order.reference} · {order.customer_name || order.status}</button>
                ))}
                {results.data.customers.map((customer) => (
                  <button key={customer.id} className="block w-full rounded px-2 py-1 text-start hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => { setSearchOpen(false); navigate(`/admin/customers/${customer.id}`); }}>{customer.name || customer.phone}</button>
                ))}
                {results.data.agents.map((agent) => (
                  <button key={agent.id} className="block w-full rounded px-2 py-1 text-start hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => { setSearchOpen(false); navigate(`/admin/agents/${agent.id}`); }}>{agent.name}</button>
                ))}
                {results.data.orders.length + results.data.customers.length + results.data.agents.length === 0 && <div className="px-2 py-2 text-slate-500">{t("empty")}</div>}
              </div>
            )}
          </form>
          <button className="relative rounded-lg p-2" onClick={() => setNotesOpen((value) => !value)} aria-label={t("notifications")}>
            <Bell size={18} />
            {(notifications.data?.unread || 0) > 0 && <span className="absolute end-1 top-1 h-2 w-2 rounded-full bg-brand" />}
          </button>
          <button className="rounded-lg p-2" onClick={toggleTheme} aria-label={dark ? t("light") : t("dark")}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
          <div className="relative">
            <button className="rounded-lg px-2 py-1 text-sm" onClick={() => setMenuOpen((value) => !value)}>{user?.full_name}</button>
            {menuOpen && (
              <div className="absolute end-0 z-20 mt-1 w-48 rounded-lg border border-slate-200 bg-white p-2 text-sm dark:border-slate-700 dark:bg-slate-900">
                <div className="px-2 py-1 text-slate-500">{t("language")}</div>
                <button className="block w-full rounded px-2 py-1 text-start hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => { applyLocale("en"); void api("/api/v1/auth/me", { method: "PATCH", body: JSON.stringify({ locale: "en" }) }); }}>English</button>
                <button className="block w-full rounded px-2 py-1 text-start hover:bg-slate-50 dark:hover:bg-slate-800" onClick={() => { applyLocale("ar"); void api("/api/v1/auth/me", { method: "PATCH", body: JSON.stringify({ locale: "ar" }) }); }}>العربية</button>
                <div className="px-2 py-1 text-xs text-slate-400">{i18n.language}</div>
              </div>
            )}
          </div>
        </header>
        {notesOpen && (
          <div className="border-b border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-2 flex items-center justify-between">
              <div className="font-medium">{t("notifications")}</div>
              <button className="text-sm text-brand" onClick={() => void api("/api/v1/notifications/read-all", { method: "POST" }).then(() => queryClient.invalidateQueries({ queryKey: ["notifications"] }))}>{t("markRead")}</button>
            </div>
            <div className="space-y-2">
              {(notifications.data?.items || []).length === 0 && <div className="text-sm text-slate-500">{t("noNotifications")}</div>}
              {notifications.data?.items.map((item) => (
                <button key={item.id} className="block w-full rounded-lg bg-slate-50 px-3 py-2 text-start text-sm dark:bg-slate-800" onClick={() => void api(`/api/v1/notifications/${item.id}/read`, { method: "POST" }).then(() => queryClient.invalidateQueries({ queryKey: ["notifications"] }))}>
                  <div className="font-medium">{item.title}</div>
                  <div className="text-slate-500">{item.body}</div>
                </button>
              ))}
            </div>
          </div>
        )}
        <main className="p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
