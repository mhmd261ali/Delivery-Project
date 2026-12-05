import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api, Order } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { formatMoney, formatWhen } from "../../lib/format";
import { DeliveryMap } from "../../components/map/DeliveryMap";
import { Button } from "../../components/ui";

const STATUSES = ["delivered", "failed", "pending", "assigned", "picked_up", "on_the_way", "cancelled"];

export function MapPage() {
  const { t } = useTranslation();
  const { settings } = useAuth();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [custom, setCustom] = useState(false);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [agent, setAgent] = useState("");
  const [status, setStatus] = useState("delivered");
  const [heat, setHeat] = useState(false);
  const [base, setBase] = useState<"street" | "satellite">("street");
  const [fit, setFit] = useState(1);
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => api<{ items: { id: string; full_name: string }[] }>("/api/v1/agents") });
  const query = new URLSearchParams();
  if (custom && from && to) {
    query.set("date_from", from);
    query.set("date_to", to);
  } else {
    query.set("year", String(year));
    query.set("month", String(month));
  }
  if (agent) query.set("agent_id", agent);
  if (status) query.append("status", status);
  const points = useQuery({
    queryKey: ["map", query.toString()],
    queryFn: () => api<{ items: Order[] }>(`/api/v1/map/deliveries?${query.toString()}`),
  });
  const markers = useMemo(
    () =>
      (points.data?.items || [])
        .filter((order) => order.delivery_lat != null && order.delivery_lng != null)
        .map((order) => ({
          id: order.id,
          lat: order.delivery_lat as number,
          lng: order.delivery_lng as number,
          status: order.status,
          popup: [
            order.reference,
            order.customer_name || "",
            order.delivery_address,
            order.customer_phone,
            order.assigned_agent?.full_name || "",
            formatMoney(order.delivery_fee, order.delivery_fee_currency),
            order.status,
            formatWhen(order.completed_at),
          ].join("<br>"),
        })),
    [points.data],
  );
  const tiles = base === "satellite" ? settings?.tiles.satellite : settings?.tiles.street;
  const shell = typeof document !== "undefined" ? document.getElementById("gis-map") : null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input type="number" value={year} onChange={(event) => setYear(Number(event.target.value))} className="w-24 rounded-lg border px-2 py-2" />
        <select value={month} onChange={(event) => setMonth(Number(event.target.value))} className="rounded-lg border px-2 py-2">
          {Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={custom} onChange={(event) => setCustom(event.target.checked)} />{t("custom")}</label>
        {custom && (
          <>
            <input type="date" value={from} onChange={(event) => setFrom(event.target.value)} className="rounded-lg border px-2 py-2" />
            <input type="date" value={to} onChange={(event) => setTo(event.target.value)} className="rounded-lg border px-2 py-2" />
          </>
        )}
        <select value={agent} onChange={(event) => setAgent(event.target.value)} className="rounded-lg border px-2 py-2">
          <option value="">{t("columns.agent")}</option>
          {agents.data?.items.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}
        </select>
        <select value={status} onChange={(event) => setStatus(event.target.value)} className="rounded-lg border px-2 py-2">
          {STATUSES.map((item) => <option key={item} value={item}>{t(`status.${item}`)}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={heat} onChange={(event) => setHeat(event.target.checked)} />{t("heatmap")}</label>
        <Button variant={base === "street" ? "primary" : "outline"} onClick={() => setBase("street")}>{t("street")}</Button>
        <Button variant={base === "satellite" ? "primary" : "outline"} onClick={() => setBase("satellite")}>{t("satellite")}</Button>
        <Button variant="outline" onClick={() => setFit((value) => value + 1)}>{t("fit")}</Button>
        <Button variant="outline" onClick={() => shell?.requestFullscreen()}>{t("fullscreen")}</Button>
      </div>
      {base === "satellite" && !settings?.tiles.satellite && <div className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{t("satelliteMissing")}</div>}
      <div id="gis-map" className="map-shell relative h-[70vh] overflow-hidden rounded-xl border border-slate-200">
        {tiles?.url ? (
          <DeliveryMap
            center={[settings?.map.lat || 33.25389, settings?.map.lng || 35.27167]}
            zoom={settings?.map.zoom || 14}
            tileUrl={tiles.url}
            attribution={tiles.attribution}
            points={markers}
            heatmap={heat}
            fitToken={fit}
            className="h-[70vh]"
          />
        ) : null}
        <div className="absolute bottom-3 start-3 z-[400] rounded-lg bg-white/95 p-3 text-xs shadow dark:bg-slate-900/95">
          <div className="mb-1 font-medium">{t("legend")}</div>
          {STATUSES.map((item) => (
            <div key={item} className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: item === "delivered" ? "#15803d" : item === "failed" ? "#b91c1c" : item === "on_the_way" ? "#c2410c" : item === "picked_up" ? "#1d4ed8" : item === "pending" ? "#6b7280" : item === "assigned" ? "#0f766e" : "#64748b" }} />
              {t(`status.${item}`)}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
