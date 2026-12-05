import { FormEvent, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, Order } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { formatMoney } from "../../lib/format";
import { DeliveryMap } from "../../components/map/DeliveryMap";
import { Badge, Button, Card, Empty, Field, Input, Modal, Select } from "../../components/ui";

type Agent = {
  id: string;
  full_name: string;
  phone: string;
  photo_url: string | null;
  employment_start_date: string | null;
  vehicle_type: string;
  vehicle_registration: string | null;
  address: string | null;
  salary: string;
  salary_currency: string;
  approval_status: string;
  is_active: boolean;
  assigned_today: number;
  completed_today: number;
  completed_month: number;
};

export function AgentsPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => api<{ items: Agent[] }>("/api/v1/agents") });

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await api("/api/v1/agents", {
      method: "POST",
      body: JSON.stringify({
        full_name: form.get("full_name"),
        phone: form.get("phone"),
        password: form.get("password"),
        employment_start_date: form.get("employment_start_date") || null,
        vehicle_type: form.get("vehicle_type"),
        vehicle_registration: form.get("vehicle_registration"),
        address: form.get("address"),
        salary_amount: form.get("salary_amount"),
        salary_currency: form.get("salary_currency"),
        approve: form.get("approve") === "on",
      }),
    });
    setOpen(false);
    await queryClient.invalidateQueries({ queryKey: ["agents"] });
  }

  return (
    <div className="space-y-4">
      <div className="flex justify-between">
        <h1 className="text-xl font-semibold">{t("agents")}</h1>
        <Button onClick={() => setOpen(true)}>{t("createAgent")}</Button>
      </div>
      <div className="grid gap-3 lg:grid-cols-2">
        {(agents.data?.items || []).map((agent) => (
          <Card key={agent.id}>
            <div className="flex gap-3">
              {agent.photo_url ? <img src={agent.photo_url} alt="" className="h-14 w-14 rounded-full object-cover" /> : <div className="grid h-14 w-14 place-items-center rounded-full bg-slate-200 text-sm">{agent.full_name.slice(0, 1)}</div>}
              <div className="min-w-0 flex-1 text-sm">
                <Link className="font-semibold text-brand" to={`/admin/agents/${agent.id}`}>{agent.full_name}</Link>
                <div>{agent.phone}</div>
                <div>{agent.vehicle_type} · {agent.vehicle_registration || "—"}</div>
                <div>{formatMoney(agent.salary, agent.salary_currency)}</div>
                <div className="mt-1 flex gap-2">
                  <Badge>{agent.approval_status}</Badge>
                  <Badge>{agent.is_active ? "active" : "inactive"}</Badge>
                </div>
                <div className="mt-2 text-slate-500">Today {agent.assigned_today} assigned · {agent.completed_today} completed · month {agent.completed_month}</div>
              </div>
            </div>
          </Card>
        ))}
      </div>
      {(agents.data?.items || []).length === 0 && <Empty text={t("empty")} />}
      <Modal open={open} title={t("createAgent")} onClose={() => setOpen(false)}>
        <form onSubmit={create} className="grid gap-3 md:grid-cols-2">
          <Field label={t("fullName")}><Input name="full_name" required /></Field>
          <Field label={t("phone")}><Input name="phone" required /></Field>
          <Field label={t("password")}><Input name="password" type="password" required /></Field>
          <Field label="Start date"><Input name="employment_start_date" type="date" /></Field>
          <Field label="Vehicle">
            <Select name="vehicle_type" defaultValue="motorcycle"><option>motorcycle</option><option>car</option><option>van</option><option>bicycle</option></Select>
          </Field>
          <Field label="Plate"><Input name="vehicle_registration" /></Field>
          <Field label="Address"><Input name="address" /></Field>
          <Field label="Salary"><Input name="salary_amount" defaultValue="0" /></Field>
          <Field label="Currency"><Select name="salary_currency" defaultValue="USD"><option>USD</option><option>LBP</option></Select></Field>
          <label className="flex items-center gap-2 text-sm"><input name="approve" type="checkbox" defaultChecked /> Approve now</label>
          <Button type="submit">{t("save")}</Button>
        </form>
      </Modal>
    </div>
  );
}

export function AgentProfilePage() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const { settings } = useAuth();
  const queryClient = useQueryClient();
  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1);
  const [selected, setSelected] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const lastDay = String(new Date(year, month, 0).getDate()).padStart(2, "0");
  const monthText = String(month).padStart(2, "0");
  const profile = useQuery({
    queryKey: ["agent", id, year, month],
    queryFn: () => api<Agent & { delivered_total: number; failed_total: number; success_percentage: string | null; calendar: { date: string; delivered: number; failed: number }[]; salary_payments: { year: number; month: number; agreed: string; currency: string; paid: string; remaining: string }[] }>(`/api/v1/agents/${id}?year=${year}&month=${month}`),
  });
  const dayOrders = useQuery({
    queryKey: ["agent-day", id, selected],
    enabled: Boolean(selected),
    queryFn: () => api<{ items: Order[] }>(`/api/v1/agents/${id}/orders?day=${selected}`),
  });
  const map = useQuery({
    queryKey: ["agent-map", id, year, month],
    queryFn: () => api<{ items: Order[] }>(`/api/v1/agents/${id}/map?date_from=${year}-${monthText}-01&date_to=${year}-${monthText}-${lastDay}`),
  });
  const data = profile.data;
  if (!data) return <Card>Loading…</Card>;
  const days = new Date(year, month, 0).getDate();
  const byDate = Object.fromEntries(data.calendar.map((item) => [item.date, item]));

  async function action(path: string, body?: unknown) {
    await api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
    await queryClient.invalidateQueries({ queryKey: ["agent", id] });
    await queryClient.invalidateQueries({ queryKey: ["agents"] });
  }

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">{data.full_name}</h1>
            <div className="text-sm">{data.phone} · {data.address || "—"}</div>
            <div className="text-sm">{data.vehicle_type} {data.vehicle_registration || ""} · since {data.employment_start_date || "—"}</div>
            <div className="text-sm">{formatMoney(data.salary, data.salary_currency)} · {data.approval_status} · {data.is_active ? "active" : "inactive"}</div>
            <div className="mt-2 text-sm">Success {data.success_percentage ?? "—"}% · delivered {data.delivered_total} · failed {data.failed_total}</div>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => void action(`/api/v1/agents/${id}/approve`)}>{t("approve")}</Button>
            <Button variant="outline" onClick={() => void action(`/api/v1/agents/${id}/reject`)}>{t("reject")}</Button>
            <Button variant="outline" onClick={() => void action(`/api/v1/agents/${id}/${data.is_active ? "deactivate" : "activate"}`)}>{data.is_active ? t("deactivate") : t("activate")}</Button>
          </div>
        </div>
        <form className="mt-3 flex gap-2" onSubmit={(event) => { event.preventDefault(); void action(`/api/v1/agents/${id}/reset-password`, { new_password: password }); setPassword(""); }}>
          <Input type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={t("resetPassword")} />
          <Button type="submit" variant="outline">{t("resetPassword")}</Button>
        </form>
      </Card>
      <div className="flex gap-2">
        <Input type="number" value={year} onChange={(event) => setYear(Number(event.target.value))} className="w-28" />
        <Select value={month} onChange={(event) => setMonth(Number(event.target.value))}>{Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}</Select>
      </div>
      <Card>
        <div className="grid grid-cols-7 gap-1 text-center text-xs">
          {Array.from({ length: days }, (_, index) => {
            const date = `${year}-${String(month).padStart(2, "0")}-${String(index + 1).padStart(2, "0")}`;
            const cell = byDate[date];
            return (
              <button key={date} className={`rounded-lg border p-2 ${selected === date ? "border-brand" : "border-slate-200"}`} onClick={() => setSelected(date)}>
                <div>{index + 1}</div>
                <div className="text-green-700">{cell?.delivered || 0}</div>
                <div className="text-red-700">{cell?.failed || 0}</div>
              </button>
            );
          })}
        </div>
      </Card>
      <Card className="h-64">
        <ResponsiveContainer>
          <BarChart data={data.calendar.map((item) => ({ date: item.date.slice(8), delivered: item.delivered, failed: item.failed }))}>
            <XAxis dataKey="date" /><YAxis allowDecimals={false} /><Tooltip />
            <Bar dataKey="delivered" fill="#15803d" /><Bar dataKey="failed" fill="#b91c1c" />
          </BarChart>
        </ResponsiveContainer>
      </Card>
      {selected && (
        <Card>
          <h2 className="mb-2 font-semibold">{selected}</h2>
          {(dayOrders.data?.items || []).map((order) => <div key={order.id} className="text-sm"><Link className="text-brand" to={`/admin/orders/${order.id}`}>{order.reference}</Link> · {order.delivery_address}</div>)}
          {(dayOrders.data?.items || []).length === 0 && <Empty text={t("empty")} />}
        </Card>
      )}
      <Card>
        <h2 className="mb-2 font-semibold">Salary history</h2>
        {data.salary_payments.map((row) => <div key={`${row.year}-${row.month}-${row.currency}`} className="text-sm">{row.year}-{row.month}: agreed {row.agreed} {row.currency}, paid {row.paid}, remaining {row.remaining}</div>)}
      </Card>
      <div className="h-80 overflow-hidden rounded-xl border">
        <DeliveryMap
          center={[settings?.map.lat || 33.25389, settings?.map.lng || 35.27167]}
          zoom={13}
          tileUrl={settings?.tiles.street?.url}
          attribution={settings?.tiles.street?.attribution}
          points={(map.data?.items || []).filter((order) => order.delivery_lat != null).map((order) => ({ id: order.id, lat: order.delivery_lat as number, lng: order.delivery_lng as number, status: order.status, popup: order.reference }))}
          className="h-80"
        />
      </div>
    </div>
  );
}
