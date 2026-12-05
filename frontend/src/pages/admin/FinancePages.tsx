import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api, getAccessToken } from "../../lib/api";
import { beirutToday, formatDayLabel, formatMoney, formatMoneyList, formatWhen, monthCells, monthLabel } from "../../lib/format";

type Money = { currency: string; amount: string };

const WEEKDAYS = {
  en: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  ar: ["إثن", "ثلا", "أرب", "خمي", "جمع", "سبت", "أحد"],
};

type IncomeDay = {
  id: string;
  reference: string;
  customer_name: string | null;
  agent_name: string | null;
  amount: string;
  currency: string;
  payment_method: string | null;
  occurred_at: string;
};

type SalaryRow = {
  agent_id: string;
  agent_name: string;
  salary_record_id: string | null;
  agreed: string;
  currency: string;
  amount_paid: string;
  remaining: string;
  payment_method: string | null;
  payment_status: string;
};

function shift(year: number, month: number, amount: number) {
  const date = new Date(year, month - 1 + amount, 1);
  return { year: date.getFullYear(), month: date.getMonth() + 1 };
}

function PageHeading({ kicker, title, detail }: { kicker: string; title: string; detail: string }) {
  return (
    <div className="mb-6">
      <div className="text-xs font-medium uppercase tracking-widest text-[#026484]">{kicker}</div>
      <h1 className="mt-1 text-4xl text-[#06243F]">{title}</h1>
      <p className="mt-2 text-base leading-6 text-[#5A7184]">{detail}</p>
    </div>
  );
}

function MonthSwitch({
  center,
  onCenter,
  onPrevious,
  onNext,
}: {
  center: string;
  onCenter: () => void;
  onPrevious: () => void;
  onNext: () => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="mb-4 flex items-center justify-between">
      <button type="button" className="rounded-full border border-[#C5D7E4] bg-white px-4 py-2 text-sm font-medium text-[#06243F]" onClick={onPrevious}>
        {t("previous")}
      </button>
      <button type="button" className="text-sm font-medium text-[#026484]" onClick={onCenter}>
        {center}
      </button>
      <button type="button" className="rounded-full border border-[#C5D7E4] bg-white px-4 py-2 text-sm font-medium text-[#06243F]" onClick={onNext}>
        {t("next")}
      </button>
    </div>
  );
}

function TotalCard({ label, value }: { label: string; value: string }) {
  return (
    <div className="mb-6 inline-block min-w-[220px] rounded-2xl border border-[#C5D7E4] bg-white p-4">
      <div className="text-xs font-medium uppercase tracking-widest text-[#026484]">{label}</div>
      <div className="mt-1 text-2xl tabular-nums text-[#06243F]">{value}</div>
    </div>
  );
}

function Banner({ children }: { children: string }) {
  return <div className="mb-4 rounded-xl bg-[#fdecec] px-4 py-3 text-sm font-medium leading-5 text-[#9b3b36]">{children}</div>;
}

export function IncomePage() {
  const { t, i18n } = useTranslation();
  const now = beirutToday();
  const [year, setYear] = useState(Number(now.slice(0, 4)));
  const [month, setMonth] = useState(Number(now.slice(5, 7)));
  const [selected, setSelected] = useState(now);
  const language = i18n.language.startsWith("ar") ? "ar" : "en";
  const summary = useQuery({
    queryKey: ["income-summary", year, month],
    queryFn: () => api<{ month: Money[] }>(`/api/v1/income/summary?year=${year}&month=${month}`),
  });
  const calendar = useQuery({
    queryKey: ["income-cal", year, month],
    queryFn: () => api<{ items: { date: string; collected: Money[]; completed: number }[] }>(`/api/v1/income/calendar?year=${year}&month=${month}`),
  });
  const inMonth = selected.startsWith(`${year}-${String(month).padStart(2, "0")}`);
  const day = useQuery({
    queryKey: ["income-day", selected],
    enabled: inMonth,
    queryFn: () => api<{ items: IncomeDay[] }>(`/api/v1/income/day?day=${selected}`),
  });
  const cells = useMemo(() => monthCells(year, month), [year, month]);
  const byDate = useMemo(() => new Map((calendar.data?.items || []).map((item) => [item.date, item])), [calendar.data]);
  const selectedEntry = byDate.get(selected);
  const weekdays = WEEKDAYS[language];
  const label = monthLabel(year, month, language);
  const error = summary.error || calendar.error || day.error;

  function go(amount: number) {
    const next = shift(year, month, amount);
    setYear(next.year);
    setMonth(next.month);
    const current = beirutToday();
    const same = next.year === Number(current.slice(0, 4)) && next.month === Number(current.slice(5, 7));
    setSelected(same ? current : `${next.year}-${String(next.month).padStart(2, "0")}-01`);
  }

  function chooseDay(iso: string) {
    setSelected(iso);
    window.setTimeout(() => document.getElementById("income-sessions")?.scrollIntoView({ behavior: "smooth", block: "start" }), 120);
  }

  const monthEnd = String(new Date(year, month, 0).getDate()).padStart(2, "0");
  const monthText = String(month).padStart(2, "0");

  return (
    <div>
      <PageHeading kicker={t("adminPortal")} title={t("income")} detail={summary.isLoading ? t("incomeLoading") : t("incomeDetail", { month: label })} />
      {error ? <Banner>{error instanceof Error ? error.message : t("empty")}</Banner> : null}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <TotalCard label={t("total")} value={formatMoneyList(summary.data?.month) === "—" ? "0.00" : formatMoneyList(summary.data?.month)} />
        <button type="button" className="mb-6 text-sm font-medium text-[#026484]" onClick={() => void download(`/api/v1/income/export?date_from=${year}-${monthText}-01&date_to=${year}-${monthText}-${monthEnd}`)}>
          {t("export")}
        </button>
      </div>
      <p className="-mt-4 mb-4 text-sm text-[#5A7184]">{t("separateCurrencies")}</p>
      <MonthSwitch center={t("thisMonth")} onCenter={() => { const current = beirutToday(); setYear(Number(current.slice(0, 4))); setMonth(Number(current.slice(5, 7))); setSelected(current); }} onPrevious={() => go(-1)} onNext={() => go(1)} />
      <div className="overflow-hidden rounded-2xl border border-[#C5D7E4] bg-white">
        <div className="flex">
          {weekdays.map((name) => (
            <div key={name} className="w-[14.285%] border-b border-[#C5D7E4] py-2 text-center text-xs font-medium uppercase text-[#5A7184]">
              {name}
            </div>
          ))}
        </div>
        <div className="flex flex-wrap">
          {cells.map((iso) => {
            const entry = byDate.get(iso);
            const inside = iso.startsWith(`${year}-${monthText}`);
            const active = iso === selected;
            const amount = formatMoneyList(entry?.collected);
            const hasAmount = Boolean(entry && entry.collected.length > 0);
            return (
              <button
                key={iso}
                type="button"
                onClick={() => chooseDay(iso)}
                className="min-h-[88px] w-[14.285%] border-b border-e border-[#C5D7E4] p-1.5 text-start"
                style={{ background: active ? "#02376A" : "transparent" }}
              >
                <div className="text-sm font-semibold" style={{ color: active ? "#ffffff" : inside ? "#06243F" : "#A8BCCB" }}>
                  {Number(iso.slice(8))}
                  {iso === now ? " ·" : ""}
                </div>
                {hasAmount ? (
                  <div className="mt-1 truncate text-xs font-medium tabular-nums" style={{ color: active ? "#F3F8FB" : inside ? "#02376A" : "#A8BCCB" }}>
                    {amount}
                  </div>
                ) : null}
              </button>
            );
          })}
        </div>
      </div>
      <div id="income-sessions" className="mt-6">
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h2 className="text-2xl text-[#06243F]">{formatDayLabel(selected, language)}</h2>
          <div className="text-base font-semibold tabular-nums text-[#06243F]">{hasCollected(selectedEntry?.collected) ? formatMoneyList(selectedEntry?.collected) : formatMoneyList([])}</div>
        </div>
        {inMonth && day.isLoading ? (
          <p className="text-base text-[#5A7184]">{t("incomeLoading")}</p>
        ) : !inMonth || !day.data || day.data.items.length === 0 ? (
          <p className="text-base text-[#5A7184]">{t("noIncomeDay")}</p>
        ) : (
          day.data.items.map((item) => (
            <div key={item.id} className="mb-2 flex items-center justify-between rounded-2xl border border-[#C5D7E4] bg-white px-4 py-3">
              <div className="me-3 min-w-0 flex-1">
                <div className="text-base font-semibold text-[#06243F]">{item.customer_name || item.reference}</div>
                <div className="mt-0.5 text-sm text-[#5A7184]">
                  {formatWhen(item.occurred_at)} · {item.agent_name || "—"} · {item.payment_method || "—"}
                </div>
              </div>
              <div className="text-base font-semibold tabular-nums text-[#06243F]">{formatMoney(item.amount, item.currency)}</div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

function hasCollected(rows?: Money[]) {
  return Boolean(rows && rows.length > 0);
}

async function download(path: string) {
  const response = await fetch(path, { headers: { Authorization: `Bearer ${getAccessToken() || ""}` } });
  if (!response.ok) return;
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "income.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export function OutcomePage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const now = beirutToday();
  const [year, setYear] = useState(Number(now.slice(0, 4)));
  const [month, setMonth] = useState(Number(now.slice(5, 7)));
  const [paying, setPaying] = useState<string | null>(null);
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("cash");
  const [notes, setNotes] = useState("");
  const [payKey, setPayKey] = useState("");
  const language = i18n.language.startsWith("ar") ? "ar" : "en";
  const data = useQuery({
    queryKey: ["outcome", year, month],
    queryFn: () => api<{ paid: Money[]; rows: SalaryRow[] }>(`/api/v1/outcome?year=${year}&month=${month}`),
  });
  const rows = data.data?.rows || [];
  const label = monthLabel(year, month, language);

  function go(step: number) {
    const next = shift(year, month, step);
    setYear(next.year);
    setMonth(next.month);
    setPaying(null);
  }

  async function pay(row: SalaryRow) {
    await api("/api/v1/outcome/payments", {
      method: "POST",
      body: JSON.stringify({
        agent_id: row.agent_id,
        salary_record_id: row.salary_record_id,
        year,
        month,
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
    await queryClient.invalidateQueries({ queryKey: ["outcome"] });
  }

  return (
    <div>
      <PageHeading kicker={t("adminPortal")} title={t("outcome")} detail={t("outcomeDetail")} />
      {data.error ? <Banner>{data.error instanceof Error ? data.error.message : t("empty")}</Banner> : null}
      <MonthSwitch
        center={label}
        onCenter={() => {
          const current = beirutToday();
          setYear(Number(current.slice(0, 4)));
          setMonth(Number(current.slice(5, 7)));
          setPaying(null);
        }}
        onPrevious={() => go(-1)}
        onNext={() => go(1)}
      />
      <TotalCard label={t("salariesPaid")} value={formatMoneyList(data.data?.paid) === "—" ? "0.00" : formatMoneyList(data.data?.paid)} />
      <p className="-mt-4 mb-4 text-sm text-[#5A7184]">{t("separateCurrencies")}</p>
      {rows.length === 0 ? (
        <p className="text-base text-[#5A7184]">{t("nothingRecorded")}</p>
      ) : (
        rows.map((row) => (
          <div key={row.agent_id} className="mb-2 rounded-2xl border border-[#C5D7E4] bg-white px-4 py-3">
            <div className="flex items-center">
              <div className="me-3 min-w-0 flex-1">
                <div className="text-base font-semibold text-[#06243F]">{row.agent_name}</div>
                <div className="mt-0.5 text-sm text-[#5A7184]">
                  {t("agreedSalary", { amount: formatMoney(row.agreed, row.currency) })}
                  {" · "}
                  {t("remainingSalary", { amount: formatMoney(row.remaining, row.currency) })}
                  {row.payment_method ? ` · ${row.payment_method}` : ""}
                </div>
              </div>
              <div className="text-base font-semibold tabular-nums text-[#06243F]">{formatMoney(row.amount_paid, row.currency)}</div>
              <button
                type="button"
                className="ms-4 text-sm font-medium text-[#026484]"
                onClick={() => {
                  setPaying(row.agent_id);
                  setAmount(row.remaining === "0.00" ? "" : row.remaining);
                  setPayKey(crypto.randomUUID());
                }}
              >
                {t("paySalary")}
              </button>
            </div>
            {paying === row.agent_id ? (
              <form
                className="mt-3 flex flex-wrap gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  void pay(row);
                }}
              >
                <input value={amount} onChange={(event) => setAmount(event.target.value)} required className="w-28 rounded-xl border border-[#C5D7E4] px-3 py-2 text-sm" />
                <select value={method} onChange={(event) => setMethod(event.target.value)} className="rounded-xl border border-[#C5D7E4] px-3 py-2 text-sm">
                  <option>cash</option>
                  <option>card</option>
                  <option>transfer</option>
                  <option>whish</option>
                  <option>omt</option>
                </select>
                <input value={notes} onChange={(event) => setNotes(event.target.value)} placeholder={t("notes")} className="min-w-40 flex-1 rounded-xl border border-[#C5D7E4] px-3 py-2 text-sm" />
                <button type="submit" className="rounded-full bg-[#02376A] px-4 py-2 text-sm font-medium text-white">{t("save")}</button>
              </form>
            ) : null}
          </div>
        ))
      )}
    </div>
  );
}
