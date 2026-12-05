import { FormEvent, useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useNavigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { DateTime } from "luxon";
import { Area, AreaChart, Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { Ban, CircleCheck, ClipboardList, MapPin, Menu, Search, UserRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { api, ApiError, getAccessToken, Order } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { beirutToday, formatDayLabel, formatMoney, formatMoneyList, formatWhen, monthCells, monthLabel, STATUS_COLOR, sumMoney } from "../../lib/format";
import { enqueueStatus, listQueue, QueueItem, removeQueueItem, saveQueueItem } from "../../lib/offline";
import { cn } from "../../lib/utils";
import { DeliveryMap } from "../../components/map/DeliveryMap";
import { Badge, Button, Card, Empty, ErrorNote, Field, Input } from "../../components/ui";

const NEXT: Record<string, string[]> = {
  assigned: ["picked_up", "failed"],
  picked_up: ["on_the_way", "failed"],
  on_the_way: ["delivered", "failed"],
};

const agentLinks = [
  ["/agent", "dashboard"],
  ["/agent/orders", "myOrders"],
  ["/agent/delivered", "deliveredTab"],
  ["/agent/payroll", "payroll"],
  ["/agent/profile", "profile"],
];

export function AgentLayout() {
  const { t } = useTranslation();
  const { settings, logout, user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [offline, setOffline] = useState(!navigator.onLine);
  useEffect(() => {
    const on = () => setOffline(false);
    const off = () => setOffline(true);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);
    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
    };
  }, []);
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
        socket.onmessage = () => void queryClient.invalidateQueries();
        socket.onclose = () => {
          if (!stopped) timer = window.setTimeout(() => void connect(), 5000);
        };
      } catch {
        if (!stopped) timer = window.setTimeout(() => void connect(), 8000);
      }
    };
    void connect();
    const flush = async () => {
      if (!navigator.onLine) return;
      const items = await listQueue();
      for (const item of items) {
        if (item.state === "conflict") continue;
        try {
          await api(`/api/v1/agent/orders/${item.orderId}/status`, { method: "POST", body: JSON.stringify(item.body) });
          if (item.photo) {
            const body = new FormData();
            body.set("file", item.photo, "proof.jpg");
            await fetch(`/api/v1/agent/orders/${item.orderId}/proofs`, { method: "POST", body, headers: { Authorization: `Bearer ${getAccessToken() || ""}` } });
          }
          await removeQueueItem(item.id);
        } catch (error) {
          if (error instanceof ApiError && (error.status === 409 || error.code === "IDEMPOTENCY_CONFLICT" || error.code === "ORDER_INVALID_TRANSITION")) {
            await saveQueueItem({ ...item, state: "conflict", message: error.message });
          } else if (error instanceof ApiError && error.status >= 400) {
            await saveQueueItem({ ...item, state: "error", message: error.message });
          } else {
            break;
          }
        }
      }
      void queryClient.invalidateQueries();
    };
    void flush();
    window.addEventListener("online", flush);
    return () => {
      stopped = true;
      if (timer) window.clearTimeout(timer);
      socket?.close();
      window.removeEventListener("online", flush);
    };
  }, [queryClient]);

  const nav = (
    <div className="flex h-full flex-col bg-navy text-slate-100">
      <div className="px-4 py-4">
        <div className="truncate text-xs text-slate-400">{settings?.company_name || t("brand")}</div>
        <div className="truncate font-semibold">{user?.full_name}</div>
        <div className="text-xs text-slate-400">{t("agentPortal")}</div>
      </div>
      <nav className="flex-1 space-y-1 px-2">
        {agentLinks.map(([href, key]) => (
          <NavLink
            key={href}
            to={href}
            end={href === "/agent"}
            onClick={() => setOpen(false)}
            className={({ isActive }) => cn("block rounded-lg px-3 py-2 text-sm", isActive ? "bg-white/10 text-white" : "text-slate-300 hover:bg-white/5")}
          >
            {t(key)}
          </NavLink>
        ))}
      </nav>
      <div className="px-2 pb-4">
        <button className="block w-full rounded-lg px-3 py-2 text-start text-sm text-slate-300 hover:bg-white/5" onClick={() => void logout().then(() => navigate("/agent/login"))}>
          {t("signOut")}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-100 md:flex dark:bg-slate-950">
      <aside className="hidden w-64 shrink-0 md:block">{nav}</aside>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden">
          <button className="absolute inset-0 bg-slate-900/40" aria-label="Close" onClick={() => setOpen(false)} />
          <div className="relative h-full w-72">{nav}</div>
        </div>
      )}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 flex items-center gap-2 border-b border-slate-200 bg-white px-3 py-3 md:hidden dark:border-slate-800 dark:bg-slate-950">
          <button className="rounded-lg p-2" onClick={() => setOpen(true)} aria-label="Menu"><Menu size={18} /></button>
          <div className="truncate font-semibold">{user?.full_name}</div>
        </header>
        {offline && <div className="bg-amber-100 px-4 py-2 text-sm text-amber-950">{t("offlineBanner")}</div>}
        <main className="p-4"><Outlet /></main>
      </div>
    </div>
  );
}

export function AgentHomePage() {
  const { t, i18n } = useTranslation();
  const { settings } = useAuth();
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const stats = useQuery({
    queryKey: ["agent-home"],
    queryFn: () =>
      api<{
        assigned_today: number;
        delivered: number;
        cancelled: number;
        month_completed: number;
        success_rate: number | null;
        daily: { day: number; delivered: number }[];
        monthly: { year: number; month: number; delivered: number }[];
      }>("/api/v1/agent/dashboard"),
  });
  const orders = useQuery({ queryKey: ["agent-map"], queryFn: () => api<{ items: Order[] }>("/api/v1/agent/map") });
  const points = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (orders.data?.items || [])
      .filter((order) => order.delivery_lat != null && order.delivery_lng != null)
      .filter((order) => {
        if (statusFilter === "active") return ["assigned", "picked_up", "on_the_way"].includes(order.status);
        if (statusFilter === "delivered") return order.status === "delivered";
        return true;
      })
      .filter((order) => !needle || `${order.reference} ${order.delivery_address}`.toLowerCase().includes(needle))
      .map((order) => ({
        id: order.id,
        lat: order.delivery_lat as number,
        lng: order.delivery_lng as number,
        status: order.status,
        popup: `${order.reference}<br>${order.delivery_address}`,
      }));
  }, [orders.data, query, statusFilter]);
  const cards = [
    { label: t("requests"), value: stats.data?.assigned_today, hint: t("today"), icon: ClipboardList, tone: "bg-[#e8f8ee] text-[#14944a]" },
    { label: t("completed"), value: stats.data?.delivered, hint: t("today"), icon: CircleCheck, tone: "bg-[#e8f8ee] text-[#14944a]" },
    { label: t("status.cancelled"), value: stats.data?.cancelled, hint: t("today"), icon: Ban, tone: "bg-[#fdecec] text-[#c24141]" },
  ];
  return (
    <div className="rounded-[28px] bg-white p-3 shadow-[0_10px_40px_rgba(15,23,42,0.06)]">
      <div className="relative h-[420px] overflow-hidden rounded-[22px] bg-[#e7ebf0]">
        <DeliveryMap
          center={[settings?.map.lat || 33.25389, settings?.map.lng || 35.27167]}
          zoom={13}
          tileUrl={settings?.tiles.street?.url}
          attribution={settings?.tiles.street?.attribution}
          points={points}
          className="h-[420px]"
          fitToken={points.length}
          zoomPosition="topright"
        />
        <div className="pointer-events-none absolute inset-x-3 top-3 z-[500] flex gap-2 pe-12">
          <label className="pointer-events-auto flex min-w-0 flex-1 items-center gap-2 rounded-full bg-white px-3 py-2 shadow-md">
            <Search size={16} className="shrink-0 text-slate-400" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={t("searchPlaces")}
              className="w-full bg-transparent text-sm text-slate-800 outline-none"
            />
          </label>
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className="pointer-events-auto rounded-full bg-white px-3 py-2 text-sm text-slate-700 shadow-md"
          >
            <option value="all">{t("all")}</option>
            <option value="active">{t("inTransit")}</option>
            <option value="delivered">{t("deliveredTab")}</option>
          </select>
        </div>
      </div>
      <div className="mt-3 grid gap-3 md:grid-cols-3">
        {cards.map((card) => (
          <div key={card.label} className="rounded-2xl border border-[#eef1f4] bg-white p-4">
            <div className={`grid h-9 w-9 place-items-center rounded-xl ${card.tone}`}>
              <card.icon size={18} />
            </div>
            <div className="mt-3 text-sm text-slate-500">{card.label}</div>
            <div className="mt-1 text-3xl font-semibold tracking-tight text-slate-900">{card.value ?? "—"}</div>
            <div className="mt-1 text-xs text-slate-400">{card.hint}</div>
          </div>
        ))}
      </div>
      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <div className="rounded-2xl border border-[#eef1f4] bg-white p-4">
          <div className="text-sm font-medium text-slate-700">{t("deliveryVolume")}</div>
          <div className="mt-2 h-36">
            <ResponsiveContainer>
              <AreaChart data={stats.data?.daily || []} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="agent-volume" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3DDC84" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#3DDC84" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="day" tick={{ fontSize: 11, fill: "#94a3b8" }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Area type="monotone" dataKey="delivered" name={t("deliveredTab")} stroke="#22c55e" strokeWidth={2.5} fill="url(#agent-volume)" dot={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex items-end justify-between gap-3">
            <div>
              <div className="text-2xl font-semibold tracking-tight text-slate-900">{stats.data?.month_completed ?? "—"}</div>
              <div className="text-xs text-slate-400">{t("deliveredThisMonth")}</div>
            </div>
            <div className="text-end">
              <div className="text-2xl font-semibold tracking-tight text-[#14944a]">{stats.data?.success_rate == null ? "—" : `${stats.data.success_rate}%`}</div>
              <div className="text-xs text-slate-400">{t("successfulDeliveries")}</div>
            </div>
          </div>
        </div>
        <div className="rounded-2xl border border-[#eef1f4] bg-white p-4">
          <div className="text-sm font-medium text-slate-700">{t("deliveriesByMonth")}</div>
          <div className="mt-2 h-52">
            <ResponsiveContainer>
              <BarChart data={(stats.data?.monthly || []).map((item) => ({ ...item, label: DateTime.fromObject({ year: item.year, month: item.month, day: 1 }).setLocale(i18n.language.startsWith("ar") ? "ar" : "en").toFormat("LLL") }))} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#94a3b8" }} axisLine={false} tickLine={false} />
                <Tooltip />
                <Bar dataKey="delivered" name={t("deliveredTab")} fill="#3DDC84" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}

const ORDER_FILTERS = [
  ["all", "all"],
  ["assigned", "status.assigned"],
  ["active", "inTransit"],
  ["delivered", "deliveredTab"],
] as const;

export function AgentOrdersPage() {
  const { t } = useTranslation();
  const { settings } = useAuth();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<(typeof ORDER_FILTERS)[number][0]>("all");
  const orders = useQuery({ queryKey: ["agent-orders"], queryFn: () => api<{ items: Order[] }>("/api/v1/agent/orders?page_size=100") });
  const items = useMemo(() => {
    const rows = [...(orders.data?.items || [])].sort((a, b) => b.created_at.localeCompare(a.created_at));
    if (filter === "assigned") return rows.filter((order) => order.status === "assigned");
    if (filter === "active") return rows.filter((order) => order.status === "picked_up" || order.status === "on_the_way");
    if (filter === "delivered") return rows.filter((order) => order.status === "delivered");
    return rows;
  }, [orders.data, filter]);
  const points = useMemo(
    () =>
      items
        .filter((order) => order.delivery_lat != null && order.delivery_lng != null)
        .map((order) => ({
          id: order.id,
          lat: order.delivery_lat as number,
          lng: order.delivery_lng as number,
          status: order.status,
          popup: `${order.reference}<br>${order.delivery_address}`,
        })),
    [items],
  );
  return (
    <div className="grid gap-3 md:h-[calc(100vh-2rem)] md:grid-cols-[minmax(280px,360px)_minmax(0,1fr)]">
      <section className="flex min-h-0 flex-col overflow-hidden rounded-[22px] bg-white shadow-[0_10px_40px_rgba(15,23,42,0.06)]">
        <div className="border-b border-[#f1f3f5] px-4 pt-4">
          <h1 className="inline-block border-b-2 border-[#f97316] pb-2 text-sm font-semibold text-slate-900">
            {t("myOrders")} ({orders.data?.items.length ?? 0})
          </h1>
        </div>
        <div className="flex flex-wrap gap-2 px-4 py-3">
          {ORDER_FILTERS.map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={cn(
                "shrink-0 rounded-full px-3 py-1 text-xs font-medium",
                filter === key ? "bg-[#fff1e8] text-[#c2410c]" : "bg-[#f4f6f8] text-slate-500",
              )}
            >
              {t(label)}
            </button>
          ))}
        </div>
        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto px-3 pb-3">
          {items.map((order) => {
            const color = STATUS_COLOR[order.status] || "#64748b";
            return (
              <button
                key={order.id}
                type="button"
                onClick={() => navigate(`/agent/orders/${order.id}`)}
                className="w-full rounded-xl border border-[#eef1f4] bg-white p-3 text-start shadow-sm hover:border-[#fdba74]"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 text-sm font-medium" style={{ color }}>
                      <span className="h-2 w-2 rounded-full" style={{ background: color }} />
                      {t(`status.${order.status}`)}
                    </div>
                    <div className="mt-0.5 text-xs text-slate-400">{order.reference}</div>
                  </div>
                  <div className="text-sm font-semibold text-slate-900">{formatMoney(order.delivery_fee, order.delivery_fee_currency)}</div>
                </div>
                <div className="mt-2 flex items-start gap-2 text-xs text-slate-600">
                  <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-[#22c55e]" />
                  <span className="min-w-0 flex-1 truncate">{order.pickup_address}</span>
                </div>
                <div className="mt-1 flex items-start gap-2 text-xs text-slate-600">
                  <MapPin size={12} className="mt-0.5 shrink-0 text-[#ef4444]" />
                  <span className="min-w-0 flex-1 truncate">{order.delivery_address}</span>
                </div>
                <div className="mt-2 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 text-xs text-slate-500">
                      <UserRound size={12} className="shrink-0" />
                      <span className="truncate">{order.customer_name || "—"}</span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400">{t("registeredOn")} {formatWhen(order.created_at)}</div>
                  </div>
                  <div className="flex shrink-0 gap-1">
                    <span className="rounded-full border border-[#fde68a] bg-[#fffbeb] px-2 py-0.5 text-[10px] font-medium uppercase text-[#b45309]">
                      {t(`paymentStatus.${order.payment_status}`, { defaultValue: order.payment_status })}
                    </span>
                    <span className="rounded-full border border-[#e5e7eb] px-2 py-0.5 text-[10px] font-medium uppercase text-slate-500">
                      {t(`priority.${order.priority}`, { defaultValue: order.priority })}
                    </span>
                  </div>
                </div>
              </button>
            );
          })}
          {orders.isSuccess && items.length === 0 && <Empty text={t("empty")} />}
        </div>
      </section>
      <div className="h-[420px] overflow-hidden rounded-[22px] bg-white shadow-[0_10px_40px_rgba(15,23,42,0.06)] md:h-full">
        <DeliveryMap
          center={[settings?.map.lat || 33.25389, settings?.map.lng || 35.27167]}
          zoom={12}
          tileUrl={settings?.tiles.street?.url}
          attribution={settings?.tiles.street?.attribution}
          points={points}
          className="h-full"
          fitToken={points.length}
          zoomPosition="bottomright"
        />
      </div>
    </div>
  );
}

const WEEKDAYS = {
  en: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  ar: ["إثن", "ثلا", "أرب", "خمي", "جمع", "سبت", "أحد"],
};

function shiftMonth(year: number, month: number, amount: number) {
  const date = new Date(year, month - 1 + amount, 1);
  return { year: date.getFullYear(), month: date.getMonth() + 1 };
}

export function AgentDeliveredPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const now = beirutToday();
  const [year, setYear] = useState(Number(now.slice(0, 4)));
  const [month, setMonth] = useState(Number(now.slice(5, 7)));
  const [selected, setSelected] = useState(now);
  const language = i18n.language.startsWith("ar") ? "ar" : "en";
  const monthText = String(month).padStart(2, "0");
  const delivered = useQuery({
    queryKey: ["agent-delivered", year, month],
    queryFn: () => api<{ items: Order[] }>(`/api/v1/agent/delivered?year=${year}&month=${month}`),
  });
  const cells = useMemo(() => monthCells(year, month), [year, month]);
  const items = delivered.data?.items || [];
  const byDate = useMemo(() => {
    const grouped = new Map<string, Order[]>();
    items.forEach((order) => {
      const list = grouped.get(order.delivery_date) || [];
      list.push(order);
      grouped.set(order.delivery_date, list);
    });
    return grouped;
  }, [items]);
  const inMonth = selected.startsWith(`${year}-${monthText}`);
  const selectedOrders = inMonth ? byDate.get(selected) || [] : [];
  const priceRows = (orders: Order[]) => orders.map((order) => ({ currency: order.delivery_fee_currency, amount: order.delivery_fee }));
  const monthIncome = sumMoney(priceRows(items));
  const dayIncome = sumMoney(priceRows(selectedOrders));
  const incomeByDate = useMemo(() => {
    const totals = new Map<string, ReturnType<typeof sumMoney>>();
    byDate.forEach((orders, iso) => {
      totals.set(iso, sumMoney(orders.map((order) => ({ currency: order.delivery_fee_currency, amount: order.delivery_fee }))));
    });
    return totals;
  }, [byDate]);
  const label = monthLabel(year, month, language);

  function go(amount: number) {
    const next = shiftMonth(year, month, amount);
    setYear(next.year);
    setMonth(next.month);
    const current = beirutToday();
    const same = next.year === Number(current.slice(0, 4)) && next.month === Number(current.slice(5, 7));
    setSelected(same ? current : `${next.year}-${String(next.month).padStart(2, "0")}-01`);
  }

  function chooseDay(iso: string) {
    setSelected(iso);
    window.setTimeout(() => document.getElementById("delivered-orders")?.scrollIntoView({ behavior: "smooth", block: "start" }), 120);
  }

  return (
    <div>
      <div className="mb-6">
        <div className="text-xs font-medium uppercase tracking-widest text-[#026484]">{t("agentPortal")}</div>
        <h1 className="mt-1 text-4xl text-[#06243F]">{t("deliveredTab")}</h1>
        <p className="mt-2 text-base leading-6 text-[#5A7184]">{delivered.isLoading ? t("loading") : t("deliveredDetail", { month: label })}</p>
      </div>
      {delivered.error ? <div className="mb-4 rounded-xl bg-[#fdecec] px-4 py-3 text-sm font-medium text-[#9b3b36]">{delivered.error instanceof Error ? delivered.error.message : t("empty")}</div> : null}
      <div className="mb-2 flex flex-wrap gap-3">
        <div className="min-w-[220px] rounded-2xl border border-[#C5D7E4] bg-white p-4">
          <div className="text-xs font-medium uppercase tracking-widest text-[#026484]">{t("completed")}</div>
          <div className="mt-1 text-2xl tabular-nums text-[#06243F]">{items.length}</div>
        </div>
        <div className="min-w-[220px] rounded-2xl border border-[#C5D7E4] bg-white p-4">
          <div className="text-xs font-medium uppercase tracking-widest text-[#026484]">{t("income")}</div>
          <div className="mt-1 text-2xl tabular-nums text-[#06243F]">{monthIncome.length ? formatMoneyList(monthIncome) : "0.00"}</div>
        </div>
      </div>
      {monthIncome.length > 1 ? <p className="mb-6 text-sm text-[#5A7184]">{t("separateCurrencies")}</p> : <div className="mb-6" />}
      <div className="mb-4 flex items-center justify-between">
        <button type="button" className="rounded-full border border-[#C5D7E4] bg-white px-4 py-2 text-sm font-medium text-[#06243F]" onClick={() => go(-1)}>{t("previous")}</button>
        <button type="button" className="text-sm font-medium text-[#026484]" onClick={() => { const current = beirutToday(); setYear(Number(current.slice(0, 4))); setMonth(Number(current.slice(5, 7))); setSelected(current); }}>{t("thisMonth")}</button>
        <button type="button" className="rounded-full border border-[#C5D7E4] bg-white px-4 py-2 text-sm font-medium text-[#06243F]" onClick={() => go(1)}>{t("next")}</button>
      </div>
      <div className="overflow-hidden rounded-2xl border border-[#C5D7E4] bg-white">
        <div className="flex">
          {WEEKDAYS[language].map((name) => (
            <div key={name} className="w-[14.285%] border-b border-[#C5D7E4] py-2 text-center text-xs font-medium uppercase text-[#5A7184]">{name}</div>
          ))}
        </div>
        <div className="flex flex-wrap">
          {cells.map((iso) => {
            const count = byDate.get(iso)?.length || 0;
            const earned = incomeByDate.get(iso) || [];
            const inside = iso.startsWith(`${year}-${monthText}`);
            const active = iso === selected;
            return (
              <button key={iso} type="button" onClick={() => chooseDay(iso)} className="min-h-[88px] w-[14.285%] border-b border-e border-[#C5D7E4] p-1.5 text-start" style={{ background: active ? "#02376A" : "transparent" }}>
                <div className="text-sm font-semibold" style={{ color: active ? "#ffffff" : inside ? "#06243F" : "#A8BCCB" }}>
                  {Number(iso.slice(8))}
                  {iso === now ? " ·" : ""}
                </div>
                {inside && earned.length > 0 ? <div className="mt-1 truncate text-xs font-medium tabular-nums" style={{ color: active ? "#F3F8FB" : "#02376A" }}>{formatMoneyList(earned)}</div> : null}
                {inside && count > 0 ? <div className="mt-0.5 text-xs tabular-nums" style={{ color: active ? "#F3F8FB" : "#5A7184" }}>{count}</div> : null}
              </button>
            );
          })}
        </div>
      </div>
      <div id="delivered-orders" className="mt-6">
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 className="text-2xl text-[#06243F]">{formatDayLabel(selected, language)}</h2>
          <div className="text-end">
            <div className="text-base font-semibold tabular-nums text-[#06243F]">{dayIncome.length ? formatMoneyList(dayIncome) : "0.00"}</div>
            <div className="text-sm tabular-nums text-[#5A7184]">{selectedOrders.length}</div>
          </div>
        </div>
        {delivered.isLoading ? (
          <p className="text-base text-[#5A7184]">{t("loading")}</p>
        ) : selectedOrders.length === 0 ? (
          <p className="text-base text-[#5A7184]">{t("noDeliveredDay")}</p>
        ) : (
          selectedOrders.map((order) => (
            <div key={order.id} className="mb-2 flex items-center justify-between gap-3 rounded-2xl border border-[#C5D7E4] bg-white px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="text-base font-semibold text-[#06243F]">{order.reference}</div>
                <div className="mt-0.5 truncate text-sm text-[#5A7184]">{order.delivery_address}</div>
              </div>
              <div className="text-end">
                <div className="text-base font-semibold tabular-nums text-[#06243F]">{formatMoney(order.delivery_fee, order.delivery_fee_currency)}</div>
                {!order.fee_collected ? <div className="text-xs font-medium text-[#9b3b36]">{t("paymentStatus.unpaid")}</div> : null}
              </div>
              <button type="button" className="rounded-lg border border-[#C5D7E4] px-3 py-2 text-sm font-medium text-[#06243F]" onClick={() => navigate(`/agent/orders/${order.id}`)}>{t("view")}</button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

function openNavigation(order: Order, template?: string) {
  if (order.delivery_lat == null || order.delivery_lng == null) {
    window.alert("Destination coordinates are not set");
    return;
  }
  const url = (template || "https://www.google.com/maps/dir/?api=1&destination={lat},{lng}")
    .replaceAll("{lat}", String(order.delivery_lat))
    .replaceAll("{lng}", String(order.delivery_lng))
    .replaceAll("{address}", encodeURIComponent(order.delivery_address));
  window.open(url, "_blank", "noopener,noreferrer");
}

export function AgentOrderPage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const { settings } = useAuth();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("customer_unavailable");
  const [notes, setNotes] = useState("");
  const [fee, setFee] = useState(true);
  const [cod, setCod] = useState(false);
  const [gps, setGps] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [key, setKey] = useState(() => crypto.randomUUID());
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const order = useQuery({ queryKey: ["agent-order", id], queryFn: () => api<{ order: Order }>(`/api/v1/agent/orders/${id}`) });
  const row = order.data?.order;
  useEffect(() => { void listQueue().then(setQueue); }, [row?.status]);
  if (!row) return <Card>{t("loading")}</Card>;
  const targets = NEXT[row.status] || [];

  async function update(target: string) {
    setError(null);
    const body: Record<string, unknown> = {
      status: target,
      notes,
      idempotency_key: key,
      collect_fee: target === "delivered" ? fee : false,
      collect_cod: target === "delivered" ? cod : false,
      failure_reason: target === "failed" ? reason : null,
    };
    if (gps) {
      try {
        const position = await new Promise<GeolocationPosition>((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 8000 }));
        body.lat = position.coords.latitude;
        body.lng = position.coords.longitude;
      } catch {
        setError("Location permission was not granted. The status can still be sent without it.");
      }
    }
    const file = (document.getElementById("proof") as HTMLInputElement | null)?.files?.[0];
    try {
      const result = await api<{ confirmed: boolean }>(`/api/v1/agent/orders/${id}/status`, { method: "POST", body: JSON.stringify(body) });
      if (file) {
        const form = new FormData();
        form.set("file", file);
        await fetch(`/api/v1/agent/orders/${id}/proofs`, { method: "POST", body: form, headers: { Authorization: `Bearer ${getAccessToken() || ""}` } });
      }
      if (result.confirmed) setKey(crypto.randomUUID());
      await queryClient.invalidateQueries({ queryKey: ["agent-order", id] });
    } catch (err) {
      if (err instanceof ApiError && err.status === 0) {
        await enqueueStatus({ id: key, orderId: id, body, photo: file, state: "pending", createdAt: new Date().toISOString() });
        setError(null);
        await queryClient.invalidateQueries();
      } else {
        setError(err instanceof Error ? err.message : "Update failed");
      }
    }
  }

  const pending = queue.find((item) => item.orderId === row.id && item.state !== "error");
  const points = [
    row.delivery_lat != null && row.delivery_lng != null
      ? { id: row.id, lat: row.delivery_lat, lng: row.delivery_lng, status: row.status, popup: row.delivery_address }
      : null,
    row.pickup_lat != null && row.pickup_lng != null
      ? { id: `${row.id}-pickup`, lat: row.pickup_lat, lng: row.pickup_lng, status: "picked_up", popup: row.pickup_address }
      : null,
  ].filter(Boolean) as { id: string; lat: number; lng: number; status: string; popup: string }[];

  return (
    <div className="grid items-start gap-4 md:grid-cols-2">
      <div className="space-y-3">
      <Card>
        <div className="flex items-start justify-between gap-2">
          <div>
            <h1 className="text-xl font-semibold">{row.reference}</h1>
            <div className="mt-1 text-sm text-slate-500">{t("registeredOn")} {formatWhen(row.created_at)}</div>
          </div>
          <Badge status={row.status}>{t(`status.${row.status}`)}</Badge>
        </div>
        <div className="mt-3 space-y-1 text-sm">
          <div>{row.customer_name || "—"} · {row.customer_phone}</div>
          <div>{t("columns.pickup")}: {row.pickup_address}</div>
          <div>{t("location")}: {row.delivery_address}</div>
          <div>{formatMoney(row.delivery_fee, row.delivery_fee_currency)}{row.cod_amount ? ` · COD ${formatMoney(row.cod_amount, row.cod_currency)}` : ""}</div>
          {row.description && <div>{row.description}</div>}
          {row.instructions && <div>{row.instructions}</div>}
        </div>
        <div className="mt-2 text-xs text-slate-500">{t("serverStatus")}: {t(`status.${row.status}`)}</div>
        {pending && <div className="mt-2 rounded-lg bg-amber-50 px-2 py-1 text-sm text-amber-900">{t("pendingSync")}: {t(`status.${String(pending.body.status)}`)} · {t("notConfirmed")}</div>}
        <div className="mt-3 grid grid-cols-2 gap-2">
          <a className="rounded-lg bg-brand px-3 py-3 text-center text-white" href={`tel:${row.customer_phone}`}>{t("callCustomer")}</a>
          <button type="button" className="rounded-lg border px-3 py-3" onClick={() => openNavigation(row, settings?.navigation_url_template)}>{t("navigate")}</button>
        </div>
      </Card>
      <Card>
        <p className="text-sm">{t("gpsNotice")}</p>
        <label className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={gps} onChange={(event) => setGps(event.target.checked)} />{t("attachLocation")}</label>
        {row.status === "on_the_way" && (
          <div className="mt-3 space-y-2 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={fee} onChange={(event) => setFee(event.target.checked)} />{t("feeCollected")}</label>
            {row.cod_amount && <label className="flex items-center gap-2"><input type="checkbox" checked={cod} onChange={(event) => setCod(event.target.checked)} />{t("codCollected")}</label>}
            <Field label={t("proof")}><Input id="proof" type="file" accept="image/jpeg,image/png,image/webp" /></Field>
          </div>
        )}
        <Field label={t("notes")}><Input value={notes} onChange={(event) => setNotes(event.target.value)} /></Field>
        {targets.includes("failed") && (
          <Field label={t("failed")}>
            <select className="w-full rounded-lg border px-3 py-2" value={reason} onChange={(event) => setReason(event.target.value)}>
              {["customer_unavailable", "customer_refused", "incorrect_address", "vehicle_issue", "other"].map((item) => <option key={item} value={item}>{t(`failure.${item}`)}</option>)}
            </select>
          </Field>
        )}
        <ErrorNote message={error} />
        <div className="mt-3 grid gap-2">
          {targets.map((target) => (
            <button key={target} className="rounded-xl bg-navy px-4 py-4 text-lg text-white" onClick={() => void update(target)}>{t(`status.${target}`)}</button>
          ))}
        </div>
        <p className="mt-3 text-xs text-slate-500">{t("noRouteEstimate")}</p>
      </Card>
      </div>
      <div className="sticky top-4 h-[70vh] overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800">
        {row.delivery_lat != null && row.delivery_lng != null ? (
          <DeliveryMap
            center={[row.delivery_lat, row.delivery_lng]}
            zoom={16}
            tileUrl={settings?.tiles.street?.url}
            attribution={settings?.tiles.street?.attribution}
            points={points}
            focus={{ lat: row.delivery_lat, lng: row.delivery_lng, token: 1 }}
            className="h-[70vh]"
          />
        ) : (
          <div className="grid h-full place-items-center p-6 text-sm text-slate-500">{t("noCoordinates")}</div>
        )}
      </div>
    </div>
  );
}

export function AgentProfilePage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  async function change(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await api("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: form.get("current"),
          new_password: form.get("next"),
          new_password_confirmation: form.get("confirm"),
        }),
      });
      setMessage("Password updated. Sign in again on this device.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not change password");
    }
  }
  return (
    <Card>
      <h1 className="text-xl font-semibold">{user?.full_name}</h1>
      <div className="text-sm text-slate-500">{user?.phone}</div>
      <form onSubmit={change} className="mt-4 space-y-3">
        <Field label="Current password"><Input name="current" type="password" required /></Field>
        <Field label={t("password")}><Input name="next" type="password" required /></Field>
        <Field label={t("confirmPassword")}><Input name="confirm" type="password" required /></Field>
        <Button type="submit">{t("save")}</Button>
      </form>
      {message && <p className="mt-3 text-sm">{message}</p>}
    </Card>
  );
}

export function RegisterPage() {
  const { t } = useTranslation();
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="grid min-h-screen place-items-center p-4">
      <Card className="w-full max-w-md">
        <h1 className="mb-3 text-xl font-semibold">{t("register")}</h1>
        <ErrorNote message={error} />
        <form className="space-y-3" onSubmit={async (event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          try {
            await api("/api/v1/auth/register", { method: "POST", body: JSON.stringify({ full_name: form.get("full_name"), phone: form.get("phone"), password: form.get("password"), password_confirmation: form.get("password_confirmation") }) });
            location.href = "/agent/pending";
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not register");
          }
        }}>
          <Field label={t("fullName")}><Input name="full_name" required /></Field>
          <Field label={t("phone")}><Input name="phone" required /></Field>
          <Field label={t("password")}><Input name="password" type="password" required /></Field>
          <Field label={t("confirmPassword")}><Input name="password_confirmation" type="password" required /></Field>
          <Button type="submit" className="w-full">{t("register")}</Button>
        </form>
      </Card>
    </div>
  );
}

export function PendingPage() {
  const { t } = useTranslation();
  return (
    <div className="grid min-h-screen place-items-center p-4">
      <Card className="max-w-md">
        <h1 className="text-xl font-semibold">{t("pendingTitle")}</h1>
        <p className="mt-2 text-sm text-slate-600">{t("pendingBody")}</p>
        <a className="mt-4 inline-block text-brand" href="/agent/login">{t("signIn")}</a>
      </Card>
    </div>
  );
}
