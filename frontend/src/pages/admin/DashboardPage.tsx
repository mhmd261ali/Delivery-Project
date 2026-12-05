import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../../lib/api";
import { formatMoneyList, presetRange, STATUS_COLOR } from "../../lib/format";
import { Card, Empty, Skeleton } from "../../components/ui";

type Money = { currency: string; amount: string };
type Summary = {
  income: Money[];
  outcome: Money[];
  net: Money[];
  total_requests: number;
  completed: number;
  failed: number;
  pending: number;
  active_agents: number;
  success_rate: string | null;
};

export function DashboardPage() {
  const { t } = useTranslation();
  const [preset, setPreset] = useState("today");
  const initial = presetRange("today");
  const [from, setFrom] = useState(initial.from);
  const [to, setTo] = useState(initial.to);
  const [sort, setSort] = useState("deliveries");
  const params = `date_from=${from}&date_to=${to}`;
  const summary = useQuery({ queryKey: ["summary", from, to], queryFn: () => api<Summary>(`/api/v1/dashboard/summary?${params}`) });
  const monthly = useQuery({ queryKey: ["monthly"], queryFn: () => api<{ items: { year: number; month: number; delivered: number }[] }>("/api/v1/dashboard/monthly-deliveries") });
  const mix = useQuery({ queryKey: ["mix", from, to], queryFn: () => api<{ items: { status: string; count: number }[] }>(`/api/v1/dashboard/status-distribution?${params}`) });
  const money = useQuery({ queryKey: ["money-chart"], queryFn: () => api<{ items: { year: number; month: number; income: Record<string, string>; salary: Record<string, string> }[] }>("/api/v1/dashboard/income-vs-salary") });
  const agents = useQuery({ queryKey: ["leaders", from, to, sort], queryFn: () => api<{ items: { agent_id: string; name: string; assigned: number; successful: number; failed: number; completion_percentage: string | null }[] }>(`/api/v1/dashboard/agent-leaderboard?${params}&sort=${sort}`) });
  const customers = useQuery({ queryKey: ["customers-board", from, to], queryFn: () => api<{ items: { customer_id: string; phone: string; name: string | null; total_calls: number; total_orders: number; successful: number; failed: number; last_order_date: string | null; fees_paid: Money[] }[] }>(`/api/v1/dashboard/customer-leaderboard?${params}`) });

  function choose(next: string) {
    setPreset(next);
    if (next !== "custom") {
      const range = presetRange(next === "week" ? "week" : next === "month" ? "month" : next === "previous" ? "previous" : next === "yesterday" ? "yesterday" : "today");
      setFrom(range.from);
      setTo(range.to);
    }
  }

  const cards = summary.data
    ? [
        [t("totalIncome"), formatMoneyList(summary.data.income)],
        [t("totalOutcome"), formatMoneyList(summary.data.outcome)],
        [t("net"), formatMoneyList(summary.data.net)],
        [t("requests"), String(summary.data.total_requests)],
        [t("completed"), String(summary.data.completed)],
        [t("failed"), String(summary.data.failed)],
        [t("pending"), String(summary.data.pending)],
        [t("activeAgents"), String(summary.data.active_agents)],
        [t("successRate"), summary.data.success_rate ? `${summary.data.success_rate}%` : "—"],
      ]
    : [];

  const moneyChart = (money.data?.items || []).map((item) => ({
    label: `${item.year}-${String(item.month).padStart(2, "0")}`,
    incomeUsd: Number(item.income.USD || 0),
    salaryUsd: Number(item.salary.USD || 0),
    incomeLbp: Number(item.income.LBP || 0),
    salaryLbp: Number(item.salary.LBP || 0),
  }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {[
          ["today", t("today")],
          ["yesterday", t("yesterday")],
          ["week", t("thisWeek")],
          ["month", t("thisMonth")],
          ["previous", t("previousMonth")],
          ["custom", t("custom")],
        ].map(([key, label]) => (
          <button key={key} className={`rounded-full px-3 py-1 text-sm ${preset === key ? "bg-brand text-white" : "bg-white dark:bg-slate-900"}`} onClick={() => choose(key)}>
            {label}
          </button>
        ))}
        {preset === "custom" && (
          <>
            <input type="date" value={from} onChange={(event) => setFrom(event.target.value)} className="rounded-lg border px-2 py-1 text-sm" />
            <input type="date" value={to} onChange={(event) => setTo(event.target.value)} className="rounded-lg border px-2 py-1 text-sm" />
          </>
        )}
      </div>
      <p className="text-xs text-slate-500">{t("separateCurrencies")}</p>
      {summary.isLoading ? (
        <div className="grid gap-3 md:grid-cols-3">{Array.from({ length: 9 }).map((_, index) => <Skeleton key={index} className="h-20" />)}</div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {cards.map(([label, value]) => (
            <Card key={label}>
              <div className="text-sm text-slate-500">{label}</div>
              <div className="mt-1 text-xl font-semibold">{value}</div>
            </Card>
          ))}
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">{t("monthlyDeliveries")}</h2>
          <div className="h-64">
            <ResponsiveContainer>
              <BarChart data={(monthly.data?.items || []).map((item) => ({ label: `${item.month}/${item.year}`, delivered: item.delivered }))}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="label" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="delivered" fill="#0f766e" radius={4} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">{t("statusMix")}</h2>
          <div className="h-64">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={mix.data?.items || []} dataKey="count" nameKey="status" innerRadius={50} outerRadius={80}>
                  {(mix.data?.items || []).map((item) => <Cell key={item.status} fill={STATUS_COLOR[item.status]} />)}
                </Pie>
                <Legend />
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
      <Card>
        <h2 className="mb-1 font-semibold">{t("incomeVsSalary")}</h2>
        <p className="mb-3 text-xs text-slate-500">USD and LBP use separate series.</p>
        <div className="h-72">
          <ResponsiveContainer>
            <BarChart data={moneyChart}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="label" />
              <YAxis />
              <Tooltip />
              <Legend />
              <Bar dataKey="incomeUsd" name="Income USD" fill="#0f766e" />
              <Bar dataKey="salaryUsd" name="Salary USD" fill="#0b1f3a" />
              <Bar dataKey="incomeLbp" name="Income LBP" fill="#14b8a6" />
              <Bar dataKey="salaryLbp" name="Salary LBP" fill="#64748b" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>
      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">{t("leaderboard")}</h2>
          <div className="flex gap-2">
            <button className="text-sm text-brand" onClick={() => setSort("deliveries")}>{t("sortDeliveries")}</button>
            <button className="text-sm text-brand" onClick={() => setSort("completion")}>{t("sortCompletion")}</button>
          </div>
        </div>
        <div className="overflow-auto">
          <table className="w-full text-sm">
            <thead className="text-start text-slate-500"><tr><th className="py-2 text-start">{t("columns.agent")}</th><th>Assigned</th><th>{t("completed")}</th><th>{t("failed")}</th><th>%</th></tr></thead>
            <tbody>
              {(agents.data?.items || []).map((row) => (
                <tr key={row.agent_id} className="border-t border-slate-100 dark:border-slate-800">
                  <td className="py-2"><Link className="text-brand" to={`/admin/agents/${row.agent_id}`}>{row.name}</Link></td>
                  <td>{row.assigned}</td><td>{row.successful}</td><td>{row.failed}</td><td>{row.completion_percentage ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {(agents.data?.items || []).length === 0 && <Empty text={t("empty")} />}
        </div>
      </Card>
      <Card>
        <h2 className="mb-1 font-semibold">{t("customers")}</h2>
        <p className="mb-3 text-xs text-slate-500">{t("callsManual")}</p>
        <div className="overflow-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-slate-500"><th className="py-2 text-start">{t("phone")}</th><th className="text-start">{t("fullName")}</th><th>Calls</th><th>Orders</th><th>OK</th><th>Failed</th><th>Last</th><th className="text-start">Fees</th></tr></thead>
            <tbody>
              {(customers.data?.items || []).map((row) => (
                <tr key={row.customer_id} className="border-t border-slate-100 dark:border-slate-800">
                  <td className="py-2"><Link className="text-brand" to={`/admin/customers/${row.customer_id}`}>{row.phone}</Link></td>
                  <td>{row.name || "—"}</td>
                  <td>{row.total_calls}</td>
                  <td>{row.total_orders}</td>
                  <td>{row.successful}</td>
                  <td>{row.failed}</td>
                  <td>{row.last_order_date || "—"}</td>
                  <td>{formatMoneyList(row.fees_paid)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
