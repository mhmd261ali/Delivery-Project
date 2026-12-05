import { DateTime } from "luxon";

export const ZONE = "Asia/Beirut";

export type Money = { currency: string; amount: string };

export function formatMoney(amount: string | number | null | undefined, currency?: string | null) {
  if (amount === null || amount === undefined || amount === "") return "—";
  const value = typeof amount === "number" ? amount.toFixed(2) : amount;
  return currency ? `${value} ${currency}` : value;
}

export function formatMoneyList(rows?: Money[] | null) {
  if (!rows || rows.length === 0) return "—";
  return rows.map((row) => formatMoney(row.amount, row.currency)).join(" · ");
}

export function sumMoney(rows: { currency: string; amount: string }[]): Money[] {
  const totals = new Map<string, number>();
  rows.forEach((row) => {
    const cents = Math.round(Number(row.amount) * 100);
    if (!row.currency || !Number.isFinite(cents)) return;
    totals.set(row.currency, (totals.get(row.currency) || 0) + cents);
  });
  return [...totals.entries()].map(([currency, cents]) => ({ currency, amount: (cents / 100).toFixed(2) }));
}

export function formatWhen(value?: string | null) {
  if (!value) return "—";
  const parsed = DateTime.fromISO(value, { zone: "utc" }).setZone(ZONE);
  if (!parsed.isValid) return value;
  return parsed.toFormat("dd LLL yyyy, HH:mm");
}

export function beirutToday() {
  return DateTime.now().setZone(ZONE).toISODate()!;
}

export function monthCells(year: number, month: number) {
  const first = DateTime.fromObject({ year, month, day: 1 }, { zone: ZONE });
  const lead = (first.weekday + 6) % 7;
  const start = first.minus({ days: lead });
  return Array.from({ length: 42 }, (_, index) => start.plus({ days: index }).toISODate()!);
}

export function monthLabel(year: number, month: number, language: string) {
  const date = DateTime.fromObject({ year, month, day: 1 }, { zone: ZONE });
  return date.setLocale(language.startsWith("ar") ? "ar" : "en").toFormat("LLLL yyyy");
}

export function formatDayLabel(iso: string, language: string) {
  const date = DateTime.fromISO(iso, { zone: ZONE });
  if (!date.isValid) return iso;
  return date.setLocale(language.startsWith("ar") ? "ar" : "en").toFormat("cccc d LLLL");
}

export function presetRange(preset: string): { from: string; to: string } {
  const now = DateTime.now().setZone(ZONE);
  if (preset === "yesterday") {
    const day = now.minus({ days: 1 }).toISODate()!;
    return { from: day, to: day };
  }
  if (preset === "week") {
    return { from: now.startOf("week").toISODate()!, to: now.toISODate()! };
  }
  if (preset === "month") {
    return { from: now.startOf("month").toISODate()!, to: now.toISODate()! };
  }
  if (preset === "previous") {
    const previous = now.minus({ months: 1 });
    return { from: previous.startOf("month").toISODate()!, to: previous.endOf("month").toISODate()! };
  }
  const today = now.toISODate()!;
  return { from: today, to: today };
}

export const STATUS_COLOR: Record<string, string> = {
  pending: "#6b7280",
  assigned: "#0f766e",
  picked_up: "#1d4ed8",
  on_the_way: "#c2410c",
  delivered: "#15803d",
  failed: "#b91c1c",
  cancelled: "#94a3b8",
};
