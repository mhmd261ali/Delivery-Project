import { Fragment, useMemo, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { DateTime } from "luxon";
import { Banknote, CalendarCheck, CircleCheck, Clock, Files, Search, Users } from "lucide-react";
import { useTranslation } from "react-i18next";
import { api } from "../../lib/api";
import { formatMoney, formatMoneyList, formatWhen, sumMoney, ZONE } from "../../lib/format";

type Money = { currency: string; amount: string };

type SalaryRow = {
  agent_id: string;
  agent_name: string;
  salary_record_id: string | null;
  agreed: string;
  currency: string;
  amount_paid: string;
  remaining: string;
  payment_date: string | null;
  payment_method: string | null;
  payment_status: string;
};

type Run = {
  year: number;
  month: number;
  paid: Money[];
  rows: SalaryRow[];
};

const PILL: Record<string, string> = {
  unpaid: "bg-[#FEF3C7] text-[#B45309]",
  partial: "bg-[#FFEDD5] text-[#C2410C]",
  paid: "bg-[#DCFCE7] text-[#15803D]",
};

export function PayrollPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [open, setOpen] = useState<string | null>(null);
  const [paying, setPaying] = useState<string | null>(null);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("cash");
  const [notes, setNotes] = useState("");
  const [payKey, setPayKey] = useState("");
  const language = i18n.language.startsWith("ar") ? "ar" : "en";
  const payroll = useQuery({
    queryKey: ["payroll"],
    queryFn: () => api<{ runs: Run[] }>("/api/v1/payroll"),
  });
  const runs = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (payroll.data?.runs || [])
      .map((run) => ({ ...run, state: runStatus(run) }))
      .filter((run) => status === "all" || run.state === status)
      .map((run) => ({ ...run, rows: needle ? run.rows.filter((row) => row.agent_name.toLowerCase().includes(needle)) : run.rows }))
      .filter((run) => run.rows.length > 0);
  }, [payroll.data, query, status]);
  const counts = useMemo(() => {
    const all = (payroll.data?.runs || []).map((run) => runStatus(run));
    return {
      total: all.length,
      unpaid: all.filter((item) => item === "unpaid").length,
      partial: all.filter((item) => item === "partial").length,
      paid: all.filter((item) => item === "paid").length,
    };
  }, [payroll.data]);
  const paidOut = useMemo(
    () => sumMoney((payroll.data?.runs || []).flatMap((run) => run.paid)),
    [payroll.data],
  );

  async function pay(run: Run, row: SalaryRow) {
    await api("/api/v1/outcome/payments", {
      method: "POST",
      body: JSON.stringify({
        agent_id: row.agent_id,
        salary_record_id: row.salary_record_id,
        year: run.year,
        month: run.month,
        amount,
        currency: row.currency,
        payment_method: method,
        notes,
        idempotency_key: payKey,
      }),
    });
    setPaying(null);
    setAmount("");
    setNotes("");
    await queryClient.invalidateQueries({ queryKey: ["payroll"] });
    await queryClient.invalidateQueries({ queryKey: ["outcome"] });
  }

  return (
    <div>
      <div className="mb-5">
        <h1 className="text-2xl font-semibold text-[#0f172a]">{t("payroll")}</h1>
        <p className="mt-1 text-sm text-[#64748b]">{t("payrollDetail")}</p>
      </div>
      {payroll.error ? <div className="mb-4 rounded-xl bg-[#fdecec] px-4 py-3 text-sm font-medium text-[#9b3b36]">{payroll.error instanceof Error ? payroll.error.message : t("empty")}</div> : null}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat icon={<Files size={18} />} color="#7c3aed" label={t("periods")} value={String(counts.total)} />
        <Stat icon={<Clock size={18} />} color="#f97316" label={t("paymentStatus.unpaid")} value={String(counts.unpaid)} />
        <Stat icon={<CalendarCheck size={18} />} color="#3b82f6" label={t("paymentStatus.partial")} value={String(counts.partial)} />
        <Stat icon={<CircleCheck size={18} />} color="#22c55e" label={t("paymentStatus.paid")} value={String(counts.paid)} />
        <Stat icon={<Banknote size={18} />} color="#16a34a" label={t("paidOut")} value={paidOut.length ? formatMoneyList(paidOut) : "0.00"} wide />
      </div>
      {paidOut.length > 1 ? <p className="mt-3 text-sm text-[#64748b]">{t("separateCurrencies")}</p> : null}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <label className="relative min-w-[220px] flex-1">
          <Search size={16} className="pointer-events-none absolute start-3 top-2.5 text-[#94a3b8]" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t("searchPayroll")} className="w-full rounded-lg border border-[#e2e8f0] bg-white py-2 ps-9 pe-3 text-sm text-[#0f172a]" />
        </label>
        <select value={status} onChange={(event) => setStatus(event.target.value)} className="rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a]">
          <option value="all">{t("allStatuses")}</option>
          <option value="unpaid">{t("paymentStatus.unpaid")}</option>
          <option value="partial">{t("paymentStatus.partial")}</option>
          <option value="paid">{t("paymentStatus.paid")}</option>
        </select>
      </div>
      <div className="mt-3 overflow-x-auto rounded-xl border border-[#e2e8f0] bg-white">
        <table className="w-full min-w-[860px] border-collapse text-sm">
          <thead>
            <tr className="border-b border-[#e2e8f0] text-start text-[11px] font-semibold uppercase tracking-wide text-[#94a3b8]">
              <th className="px-4 py-3 font-semibold">ID</th>
              <th className="px-4 py-3 font-semibold">{t("payPeriod")}</th>
              <th className="px-4 py-3 font-semibold">{t("payDate")}</th>
              <th className="px-4 py-3 font-semibold">{t("statusLabel")}</th>
              <th className="px-4 py-3 font-semibold">{t("agentsColumn")}</th>
              <th className="px-4 py-3 font-semibold">{t("agreed")}</th>
              <th className="px-4 py-3 font-semibold">{t("paidColumn")}</th>
              <th className="px-4 py-3 font-semibold">{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {payroll.isLoading ? (
              <tr><td colSpan={8} className="px-4 py-8 text-[#64748b]">{t("loading")}</td></tr>
            ) : runs.length === 0 ? (
              <tr><td colSpan={8} className="px-4 py-8 text-[#64748b]">{t("nothingRecorded")}</td></tr>
            ) : runs.map((run) => {
              const key = `${run.year}-${run.month}`;
              const period = periodLabel(run.year, run.month, language);
              const state = run.state;
              const agreed = sumMoney(run.rows.map((row) => ({ currency: row.currency, amount: row.agreed })));
              const paid = sumMoney(run.rows.map((row) => ({ currency: row.currency, amount: row.amount_paid })));
              const latest = run.rows.map((row) => row.payment_date).filter(Boolean).sort().at(-1) || null;
              return (
                <Fragment key={key}>
                  <tr className="border-b border-[#f1f5f9]">
                    <td className="px-4 py-4 text-[#64748b]">#{String(run.year).slice(2)}{String(run.month).padStart(2, "0")}</td>
                    <td className="px-4 py-4">
                      <div className="font-medium text-[#0f172a]">{period.range}</div>
                      <div className="text-xs text-[#94a3b8]">{period.year} · {t("monthlyPay")}</div>
                    </td>
                    <td className="px-4 py-4 text-[#334155]">{latest ? formatPayDate(latest, language) : "—"}</td>
                    <td className="px-4 py-4"><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide ${PILL[state]}`}>{t(`paymentStatus.${state}`)}</span></td>
                    <td className="px-4 py-4 text-[#334155]"><span className="inline-flex items-center gap-1"><Users size={14} />{run.rows.length}</span></td>
                    <td className="px-4 py-4 font-medium tabular-nums text-[#0f172a]">{formatMoneyList(agreed)}</td>
                    <td className="px-4 py-4 font-medium tabular-nums text-[#0f172a]">{paid.length ? formatMoneyList(paid) : "0.00"}</td>
                    <td className="px-4 py-4">
                      <button type="button" className="rounded-lg border border-[#e2e8f0] px-3 py-1.5 text-sm text-[#334155]" onClick={() => setOpen(open === key ? null : key)}>{t("actions")}</button>
                    </td>
                  </tr>
                  {open === key ? (
                    <tr key={`${key}-agents`} className="border-b border-[#f1f5f9] bg-[#f8fafc]">
                      <td colSpan={8} className="px-4 py-3">
                        <div className="space-y-2">
                          {run.rows.map((row) => {
                            const payId = `${key}-${row.agent_id}`;
                            return (
                              <div key={row.agent_id} className="rounded-lg border border-[#e2e8f0] bg-white px-3 py-2">
                                <div className="flex flex-wrap items-center gap-3">
                                  <div className="min-w-0 flex-1">
                                    <div className="font-medium text-[#0f172a]">{row.agent_name}</div>
                                    <div className="text-xs text-[#64748b]">{t("remainingSalary", { amount: formatMoney(row.remaining, row.currency) })}</div>
                                  </div>
                                  <div className="text-end">
                                    <div className="font-medium tabular-nums text-[#0f172a]">{formatMoney(row.amount_paid, row.currency)}</div>
                                    <div className="text-xs text-[#94a3b8]">{formatMoney(row.agreed, row.currency)}</div>
                                  </div>
                                  <button
                                    type="button"
                                    className="text-sm font-medium text-[#026484]"
                                    onClick={() => {
                                      setPaying(payId);
                                      setAmount(row.remaining === "0.00" ? "" : row.remaining);
                                      setMethod(row.payment_method || "cash");
                                      setPayKey(crypto.randomUUID());
                                    }}
                                  >
                                    {t("paySalary")}
                                  </button>
                                </div>
                                {paying === payId ? (
                                  <form className="mt-2 flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); void pay(run, row); }}>
                                    <input value={amount} onChange={(event) => setAmount(event.target.value)} required className="w-28 rounded-lg border border-[#e2e8f0] px-2 py-1.5 text-sm" />
                                    <select value={method} onChange={(event) => setMethod(event.target.value)} className="rounded-lg border border-[#e2e8f0] px-2 py-1.5 text-sm">
                                      <option>cash</option>
                                      <option>card</option>
                                      <option>transfer</option>
                                      <option>whish</option>
                                      <option>omt</option>
                                    </select>
                                    <input value={notes} onChange={(event) => setNotes(event.target.value)} placeholder={t("notes")} className="min-w-28 flex-1 rounded-lg border border-[#e2e8f0] px-2 py-1.5 text-sm" />
                                    <button type="submit" className="rounded-full bg-[#2563eb] px-3 py-1.5 text-sm font-medium text-white">{t("save")}</button>
                                  </form>
                                ) : null}
                              </div>
                            );
                          })}
                        </div>
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-[#94a3b8]">{t("partialOk")}</p>
    </div>
  );
}

function Stat({ icon, color, label, value, wide }: { icon: ReactNode; color: string; label: string; value: string; wide?: boolean }) {
  return (
    <div className={`rounded-xl border border-[#e2e8f0] bg-white px-4 py-4 ${wide ? "sm:col-span-2 xl:col-span-1" : ""}`} style={{ borderInlineStart: `4px solid ${color}` }}>
      <div className="flex items-center gap-3">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-lg text-white" style={{ background: color }}>{icon}</div>
        <div className="min-w-0">
          <div className="text-xs text-[#64748b]">{label}</div>
          <div className="truncate text-xl font-semibold tabular-nums text-[#0f172a]">{value}</div>
        </div>
      </div>
    </div>
  );
}

function runStatus(run: Run) {
  const states = new Set(run.rows.map((row) => row.payment_status));
  if (states.size === 1 && states.has("paid")) return "paid";
  if (states.size === 1 && states.has("unpaid")) return "unpaid";
  return "partial";
}

function periodLabel(year: number, month: number, language: string) {
  const start = DateTime.fromObject({ year, month, day: 1 }, { zone: ZONE });
  const end = start.endOf("month");
  const locale = language.startsWith("ar") ? "ar" : "en";
  return {
    range: `${start.setLocale(locale).toFormat("LLL d")} – ${end.setLocale(locale).toFormat("LLL d")}`,
    year: start.setLocale(locale).toFormat("yyyy"),
  };
}

function formatPayDate(value: string, language: string) {
  const parsed = DateTime.fromISO(value, { zone: "utc" }).setZone(ZONE);
  if (!parsed.isValid) return formatWhen(value);
  return parsed.setLocale(language.startsWith("ar") ? "ar" : "en").toFormat("LLL d, yyyy");
}

type PayLine = {
  id: string;
  amount: string;
  paid_at: string;
  payment_method: string;
  notes: string | null;
};

type AgentSalary = SalaryRow & {
  year: number;
  month: number;
  payments: PayLine[];
};

export function AgentPayrollPage() {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const [open, setOpen] = useState<string | null>(null);
  const language = i18n.language.startsWith("ar") ? "ar" : "en";
  const payroll = useQuery({
    queryKey: ["agent-payroll"],
    queryFn: () => api<{ rows: AgentSalary[] }>("/api/v1/agent/payroll"),
  });
  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return (payroll.data?.rows || []).filter((row) => {
      if (status !== "all" && row.payment_status !== status) return false;
      if (!needle) return true;
      const period = periodLabel(row.year, row.month, language);
      return `${period.range} ${period.year}`.toLowerCase().includes(needle);
    });
  }, [payroll.data, query, status, language]);
  const counts = useMemo(() => {
    const all = payroll.data?.rows || [];
    return {
      total: all.length,
      unpaid: all.filter((row) => row.payment_status === "unpaid").length,
      partial: all.filter((row) => row.payment_status === "partial").length,
      paid: all.filter((row) => row.payment_status === "paid").length,
    };
  }, [payroll.data]);
  const paidOut = useMemo(
    () => sumMoney((payroll.data?.rows || []).map((row) => ({ currency: row.currency, amount: row.amount_paid }))),
    [payroll.data],
  );

  return (
    <div>
      <div className="mb-5">
        <h1 className="text-2xl font-semibold text-[#0f172a]">{t("payroll")}</h1>
        <p className="mt-1 text-sm text-[#64748b]">{t("myPayrollDetail")}</p>
      </div>
      {payroll.error ? <div className="mb-4 rounded-xl bg-[#fdecec] px-4 py-3 text-sm font-medium text-[#9b3b36]">{payroll.error instanceof Error ? payroll.error.message : t("empty")}</div> : null}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat icon={<Files size={18} />} color="#7c3aed" label={t("periods")} value={String(counts.total)} />
        <Stat icon={<Clock size={18} />} color="#f97316" label={t("paymentStatus.unpaid")} value={String(counts.unpaid)} />
        <Stat icon={<CalendarCheck size={18} />} color="#3b82f6" label={t("paymentStatus.partial")} value={String(counts.partial)} />
        <Stat icon={<CircleCheck size={18} />} color="#22c55e" label={t("paymentStatus.paid")} value={String(counts.paid)} />
        <Stat icon={<Banknote size={18} />} color="#16a34a" label={t("paidOut")} value={paidOut.length ? formatMoneyList(paidOut) : "0.00"} wide />
      </div>
      {paidOut.length > 1 ? <p className="mt-3 text-sm text-[#64748b]">{t("separateCurrencies")}</p> : null}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <label className="relative min-w-[220px] flex-1">
          <Search size={16} className="pointer-events-none absolute start-3 top-2.5 text-[#94a3b8]" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t("payPeriod")} className="w-full rounded-lg border border-[#e2e8f0] bg-white py-2 ps-9 pe-3 text-sm text-[#0f172a]" />
        </label>
        <select value={status} onChange={(event) => setStatus(event.target.value)} className="rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a]">
          <option value="all">{t("allStatuses")}</option>
          <option value="unpaid">{t("paymentStatus.unpaid")}</option>
          <option value="partial">{t("paymentStatus.partial")}</option>
          <option value="paid">{t("paymentStatus.paid")}</option>
        </select>
      </div>
      <div className="mt-3 overflow-x-auto rounded-xl border border-[#e2e8f0] bg-white">
        <table className="w-full min-w-[720px] border-collapse text-sm">
          <thead>
            <tr className="border-b border-[#e2e8f0] text-start text-[11px] font-semibold uppercase tracking-wide text-[#94a3b8]">
              <th className="px-4 py-3 font-semibold">ID</th>
              <th className="px-4 py-3 font-semibold">{t("payPeriod")}</th>
              <th className="px-4 py-3 font-semibold">{t("payDate")}</th>
              <th className="px-4 py-3 font-semibold">{t("statusLabel")}</th>
              <th className="px-4 py-3 font-semibold">{t("agreed")}</th>
              <th className="px-4 py-3 font-semibold">{t("paidColumn")}</th>
              <th className="px-4 py-3 font-semibold">{t("actions")}</th>
            </tr>
          </thead>
          <tbody>
            {payroll.isLoading ? (
              <tr><td colSpan={7} className="px-4 py-8 text-[#64748b]">{t("loading")}</td></tr>
            ) : rows.length === 0 ? (
              <tr><td colSpan={7} className="px-4 py-8 text-[#64748b]">{t("nothingRecorded")}</td></tr>
            ) : rows.map((row) => {
              const key = `${row.year}-${row.month}`;
              const period = periodLabel(row.year, row.month, language);
              return (
                <Fragment key={key}>
                  <tr className="border-b border-[#f1f5f9]">
                    <td className="px-4 py-4 text-[#64748b]">#{String(row.year).slice(2)}{String(row.month).padStart(2, "0")}</td>
                    <td className="px-4 py-4">
                      <div className="font-medium text-[#0f172a]">{period.range}</div>
                      <div className="text-xs text-[#94a3b8]">{period.year} · {t("monthlyPay")}</div>
                    </td>
                    <td className="px-4 py-4 text-[#334155]">{row.payment_date ? formatPayDate(row.payment_date, language) : "—"}</td>
                    <td className="px-4 py-4"><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide ${PILL[row.payment_status]}`}>{t(`paymentStatus.${row.payment_status}`)}</span></td>
                    <td className="px-4 py-4 font-medium tabular-nums text-[#0f172a]">{formatMoney(row.agreed, row.currency)}</td>
                    <td className="px-4 py-4 font-medium tabular-nums text-[#0f172a]">{formatMoney(row.amount_paid, row.currency)}</td>
                    <td className="px-4 py-4">
                      <button type="button" className="rounded-lg border border-[#e2e8f0] px-3 py-1.5 text-sm text-[#334155]" onClick={() => setOpen(open === key ? null : key)}>{t("actions")}</button>
                    </td>
                  </tr>
                  {open === key ? (
                    <tr className="border-b border-[#f1f5f9] bg-[#f8fafc]">
                      <td colSpan={7} className="px-4 py-3">
                        {row.payments.length === 0 ? (
                          <p className="text-sm text-[#64748b]">{t("noPayments")}</p>
                        ) : row.payments.map((payment) => (
                          <div key={payment.id} className="mb-2 flex items-center justify-between rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 last:mb-0">
                            <div>
                              <div className="font-medium text-[#0f172a]">{formatPayDate(payment.paid_at, language)}</div>
                              <div className="text-xs text-[#64748b]">{payment.payment_method}{payment.notes ? ` · ${payment.notes}` : ""}</div>
                            </div>
                            <div className="font-medium tabular-nums text-[#0f172a]">{formatMoney(payment.amount, row.currency)}</div>
                          </div>
                        ))}
                        <div className="mt-2 text-sm text-[#64748b]">{t("remainingSalary", { amount: formatMoney(row.remaining, row.currency) })}</div>
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
