import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api, getAccessToken, Order, Page } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { beirutToday, formatMoney, formatWhen } from "../../lib/format";
import { DeliveryMap } from "../../components/map/DeliveryMap";
import { draftFromOrder, emptyDraft, OrderForm, toPayload } from "../../components/OrderForm";
import { Badge, Button, Empty, Modal } from "../../components/ui";

async function downloadCsv(path: string, filename: string) {
  const response = await fetch(path, { headers: { Authorization: `Bearer ${getAccessToken() || ""}` } });
  if (!response.ok) return;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function OrdersPage() {
  const { t } = useTranslation();
  const { settings } = useAuth();
  const queryClient = useQueryClient();
  const [day, setDay] = useState(beirutToday());
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [agent, setAgent] = useState("");
  const [sort, setSort] = useState("created_at");
  const [direction, setDirection] = useState("desc");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Order | null>(null);
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => api<{ items: { id: string; full_name: string }[] }>("/api/v1/agents") });
  const query = new URLSearchParams({ delivery_date: day, page: String(page), page_size: "25", sort, direction });
  if (q.trim()) query.set("q", q.trim());
  if (status) query.append("status", status);
  if (agent) query.set("agent_id", agent);
  const orders = useQuery({ queryKey: ["orders", query.toString()], queryFn: () => api<Page<Order>>(`/api/v1/orders?${query.toString()}`) });
  const points = useMemo(
    () =>
      (orders.data?.items || [])
        .filter((order) => order.delivery_lat != null && order.delivery_lng != null)
        .map((order) => ({
          id: order.id,
          lat: order.delivery_lat as number,
          lng: order.delivery_lng as number,
          status: order.status,
          popup: `<strong>${order.reference}</strong><br>${order.customer_name || ""}<br>${order.delivery_address}`,
        })),
    [orders.data],
  );

  async function save(draft: ReturnType<typeof emptyDraft>) {
    const payload = toPayload(draft);
    if (editing) await api(`/api/v1/orders/${editing.id}`, { method: "PUT", body: JSON.stringify(payload) });
    else await api("/api/v1/orders", { method: "POST", body: JSON.stringify(payload) });
    setOpen(false);
    setEditing(null);
    await queryClient.invalidateQueries({ queryKey: ["orders"] });
  }

  function toggleSort(column: string) {
    if (sort === column) setDirection(direction === "asc" ? "desc" : "asc");
    else {
      setSort(column);
      setDirection("asc");
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <input type="date" value={day} onChange={(event) => { setDay(event.target.value); setPage(1); }} className="rounded-lg border px-3 py-2" />
        <input value={q} onChange={(event) => { setQ(event.target.value); setPage(1); }} placeholder={t("search")} className="rounded-lg border px-3 py-2" />
        <select value={status} onChange={(event) => setStatus(event.target.value)} className="rounded-lg border px-3 py-2">
          <option value="">{t("columns.status")}</option>
          {Object.keys({ pending: 1, assigned: 1, picked_up: 1, on_the_way: 1, delivered: 1, failed: 1, cancelled: 1 }).map((item) => <option key={item} value={item}>{t(`status.${item}`)}</option>)}
        </select>
        <select value={agent} onChange={(event) => setAgent(event.target.value)} className="rounded-lg border px-3 py-2">
          <option value="">{t("columns.agent")}</option>
          {agents.data?.items.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}
        </select>
        <Button onClick={() => { setEditing(null); setOpen(true); }}>{t("createOrder")}</Button>
        <Button variant="outline" onClick={() => void downloadCsv(`/api/v1/orders/export?${query.toString()}`, "orders.csv")}>{t("export")}</Button>
      </div>
      <div className="map-shell h-80 overflow-hidden rounded-xl border border-slate-200">
        <DeliveryMap
          center={[settings?.map.lat || 33.25389, settings?.map.lng || 35.27167]}
          zoom={settings?.map.zoom || 13}
          tileUrl={settings?.tiles.street?.url}
          attribution={settings?.tiles.street?.attribution}
          points={points}
          className="h-80"
          fitToken={points.length}
        />
      </div>
      <div className="overflow-auto rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <table className="min-w-[1100px] w-full text-sm">
          <thead className="bg-slate-50 text-slate-500 dark:bg-slate-950">
            <tr>
              {[
                ["reference", t("columns.order")],
                ["created_at", t("columns.created")],
                ["customer_name", t("columns.customer")],
                ["phone", t("columns.phone")],
                ["pickup", t("columns.pickup")],
                ["delivery", t("columns.delivery")],
                ["agent", t("columns.agent")],
                ["delivery_fee", t("columns.fee")],
                ["cod", t("columns.cod")],
                ["method", t("columns.method")],
                ["payment", t("columns.payment")],
                ["status", t("columns.status")],
                ["actions", t("columns.actions")],
              ].map(([key, label]) => (
                <th key={key} className="px-2 py-2 text-start font-medium">
                  <button onClick={() => ["reference", "created_at", "customer_name", "delivery_fee", "status"].includes(key) && toggleSort(key)}>{label}</button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(orders.data?.items || []).map((order) => (
              <tr key={order.id} className="border-t border-slate-100 dark:border-slate-800">
                <td className="px-2 py-2"><Link className="text-brand" to={`/admin/orders/${order.id}`}>{order.reference}</Link></td>
                <td className="px-2">{formatWhen(order.created_at)}</td>
                <td className="px-2">{order.customer_name || "—"}</td>
                <td className="px-2">{order.customer_phone}</td>
                <td className="px-2">{order.pickup_address}</td>
                <td className="px-2">{order.delivery_address}</td>
                <td className="px-2">{order.assigned_agent?.full_name || "—"}</td>
                <td className="px-2">{formatMoney(order.delivery_fee, order.delivery_fee_currency)}</td>
                <td className="px-2">{formatMoney(order.cod_amount, order.cod_currency)}</td>
                <td className="px-2">{order.payment_method}</td>
                <td className="px-2">{order.payment_status}</td>
                <td className="px-2"><Badge status={order.status}>{t(`status.${order.status}`)}</Badge></td>
                <td className="px-2">
                  <button className="text-brand" onClick={() => { setEditing(order); setOpen(true); }}>{t("editOrder")}</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {(orders.data?.items || []).length === 0 && <Empty text={t("empty")} />}
      </div>
      <div className="flex items-center gap-2 text-sm">
        <Button variant="outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Prev</Button>
        <span>{page} / {Math.max(1, Math.ceil((orders.data?.total || 0) / 25))}</span>
        <Button variant="outline" disabled={(orders.data?.total || 0) <= page * 25} onClick={() => setPage(page + 1)}>Next</Button>
      </div>
      <Modal open={open} title={editing ? t("editOrder") : t("createOrder")} onClose={() => setOpen(false)}>
        <OrderForm initial={editing ? draftFromOrder(editing) : emptyDraft(day)} onSubmit={save} />
      </Modal>
    </div>
  );
}

export function RegisterOrderPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [formKey, setFormKey] = useState(0);
  const [created, setCreated] = useState<Order | null>(null);

  async function save(draft: ReturnType<typeof emptyDraft>) {
    const order = await api<Order>("/api/v1/orders", { method: "POST", body: JSON.stringify(toPayload(draft)) });
    setCreated(order);
    setFormKey((value) => value + 1);
    await queryClient.invalidateQueries({ queryKey: ["orders"] });
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("registerOrder")}</h1>
      {created && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-950">
          <span>{t("orderRegistered", { reference: created.reference })}</span>
          <span className="flex gap-3">
            <Link className="font-medium text-brand" to={`/admin/orders/${created.id}`}>{t("viewOrder")}</Link>
            <button type="button" className="font-medium text-[#026484]" onClick={() => setCreated(null)}>{t("registerAnother")}</button>
          </span>
        </div>
      )}
      <OrderForm key={formKey} initial={emptyDraft(beirutToday())} onSubmit={save} submitLabel={t("registerOrder")} />
    </div>
  );
}
