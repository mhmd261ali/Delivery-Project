import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api, Order } from "../../lib/api";
import { formatMoney, formatWhen } from "../../lib/format";
import { draftFromOrder, OrderForm, toPayload } from "../../components/OrderForm";
import { Badge, Button, Card, ErrorNote, Field, Input, Modal, Select } from "../../components/ui";

export function OrderDetailPage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [agent, setAgent] = useState("");
  const [error, setError] = useState<string | null>(null);
  const order = useQuery({ queryKey: ["order", id], queryFn: () => api<Order>(`/api/v1/orders/${id}`) });
  const history = useQuery({ queryKey: ["history", id], queryFn: () => api<{ items: { id: string; from_status: string | null; to_status: string; note: string | null; created_at: string; failure_reason: string | null }[] }>(`/api/v1/orders/${id}/history`) });
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => api<{ items: { id: string; full_name: string; approval_status: string; is_active: boolean }[] }>("/api/v1/agents") });

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      await queryClient.invalidateQueries({ queryKey: ["order", id] });
      await queryClient.invalidateQueries({ queryKey: ["history", id] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    }
  }

  if (!order.data) return <Card>Loading…</Card>;
  const row = order.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold">{row.reference}</h1>
          <Badge status={row.status}>{t(`status.${row.status}`)}</Badge>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setEditing(true)}>{t("editOrder")}</Button>
          <Button variant="danger" onClick={() => void run(() => api(`/api/v1/orders/${id}/cancel`, { method: "POST" }))}>{t("cancel")}</Button>
        </div>
      </div>
      <ErrorNote message={error} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <div className="space-y-1 text-sm">
            <div>{row.customer_name || "—"} · {row.customer_phone}</div>
            <div>{t("columns.pickup")}: {row.pickup_address}</div>
            <div>{t("columns.delivery")}: {row.delivery_address}</div>
            <div>{formatMoney(row.delivery_fee, row.delivery_fee_currency)} · {row.payment_method} · {row.payment_status}</div>
            <div>{t("columns.cod")}: {formatMoney(row.cod_amount, row.cod_currency)}</div>
            <div>{row.instructions}</div>
            <div className="text-slate-500">{formatWhen(row.created_at)} → {formatWhen(row.completed_at)}</div>
            <Link className="text-brand" to={`/admin/customers/${row.customer_id}`}>{t("customers")}</Link>
          </div>
        </Card>
        <Card>
          <div className="flex gap-2">
            <Select value={agent} onChange={(event) => setAgent(event.target.value)}>
              <option value="">{t("assign")}</option>
              {agents.data?.items.filter((item) => item.approval_status === "approved" && item.is_active).map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}
            </Select>
            <Button onClick={() => agent && void run(() => api(`/api/v1/orders/${id}/assign`, { method: "POST", body: JSON.stringify({ agent_id: agent }) }))}>{t("reassign")}</Button>
          </div>
          <div className="mt-3 text-sm">{t("columns.agent")}: {row.assigned_agent?.full_name || "—"}</div>
          {!row.fee_collected && row.status === "delivered" && (
            <Button className="mt-3" onClick={() => void run(() => api(`/api/v1/orders/${id}/payments`, { method: "POST", body: JSON.stringify({ collect_fee: true, collect_cod: false, idempotency_key: crypto.randomUUID() }) }))}>{t("feeCollected")}</Button>
          )}
        </Card>
      </div>
      <Card>
        <h2 className="mb-3 font-semibold">{t("history")}</h2>
        <ol className="space-y-2 text-sm">
          {(history.data?.items || []).map((item) => (
            <li key={item.id} className="border-s-2 border-brand ps-3">
              <div>{item.from_status || "—"} → {t(`status.${item.to_status}`)}</div>
              <div className="text-slate-500">{formatWhen(item.created_at)} {item.note || ""} {item.failure_reason ? t(`failure.${item.failure_reason}`) : ""}</div>
            </li>
          ))}
        </ol>
      </Card>
      <Modal open={editing} title={t("editOrder")} onClose={() => setEditing(false)}>
        <OrderForm
          initial={draftFromOrder(row)}
          onSubmit={async (draft) => {
            await api(`/api/v1/orders/${id}`, { method: "PUT", body: JSON.stringify(toPayload(draft)) });
            setEditing(false);
            await queryClient.invalidateQueries({ queryKey: ["order", id] });
          }}
        />
      </Modal>
    </div>
  );
}

export function CustomerPage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [notes, setNotes] = useState("");
  const orders = useQuery({ queryKey: ["customer-orders", id], queryFn: () => api<{ items: Order[] }>(`/api/v1/customers/${id}/orders`) });
  const phone = orders.data?.items[0]?.customer_phone || "";
  const name = orders.data?.items[0]?.customer_name || "";
  return (
    <div className="space-y-4">
      <Card>
        <h1 className="text-xl font-semibold">{name || phone}</h1>
        <div className="text-sm text-slate-500">{phone}</div>
        <p className="mt-2 text-sm">{t("callsManual")}</p>
        <form
          className="mt-3 flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            void api("/api/v1/calls", { method: "POST", body: JSON.stringify({ phone, name, notes, customer_id: id }) }).then(() => {
              setNotes("");
              void queryClient.invalidateQueries();
            });
          }}
        >
          <Field label={t("notes")}><Input value={notes} onChange={(event) => setNotes(event.target.value)} /></Field>
          <Button type="submit">{t("logCall")}</Button>
        </form>
      </Card>
      <Card>
        <table className="w-full text-sm">
          <tbody>
            {(orders.data?.items || []).map((order) => (
              <tr key={order.id} className="border-t border-slate-100">
                <td className="py-2"><Link className="text-brand" to={`/admin/orders/${order.id}`}>{order.reference}</Link></td>
                <td>{order.delivery_date}</td>
                <td><Badge status={order.status}>{t(`status.${order.status}`)}</Badge></td>
                <td>{formatMoney(order.delivery_fee, order.delivery_fee_currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
