import { FormEvent, useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api } from "../lib/api";
import { isShortMapLink, parseCoordinates } from "../lib/coords";
import { useAuth } from "../lib/auth";
import { DeliveryMap } from "./map/DeliveryMap";
import { Button, ErrorNote, Field, Input, Select, TextArea } from "./ui";

export type OrderDraft = {
  customer_phone: string;
  customer_name: string;
  pickup_address: string;
  pickup_lat: string;
  pickup_lng: string;
  delivery_address: string;
  delivery_lat: string;
  delivery_lng: string;
  delivery_date: string;
  assigned_agent_id: string;
  delivery_fee: string;
  delivery_fee_currency: string;
  cod_amount: string;
  cod_currency: string;
  payment_method: string;
  description: string;
  instructions: string;
  priority: string;
};

export const emptyDraft = (date: string): OrderDraft => ({
  customer_phone: "",
  customer_name: "",
  pickup_address: "",
  pickup_lat: "",
  pickup_lng: "",
  delivery_address: "",
  delivery_lat: "",
  delivery_lng: "",
  delivery_date: date,
  assigned_agent_id: "",
  delivery_fee: "",
  delivery_fee_currency: "USD",
  cod_amount: "",
  cod_currency: "",
  payment_method: "cash",
  description: "",
  instructions: "",
  priority: "normal",
});

export function draftFromOrder(order: {
  customer_phone: string;
  customer_name: string | null;
  pickup_address: string;
  pickup_lat: number | null;
  pickup_lng: number | null;
  delivery_address: string;
  delivery_lat: number | null;
  delivery_lng: number | null;
  delivery_date: string;
  assigned_agent: { id: string } | null;
  delivery_fee: string;
  delivery_fee_currency: string;
  cod_amount: string | null;
  cod_currency: string | null;
  payment_method: string;
  description: string | null;
  instructions: string | null;
  priority: string;
}): OrderDraft {
  return {
    customer_phone: order.customer_phone,
    customer_name: order.customer_name || "",
    pickup_address: order.pickup_address,
    pickup_lat: order.pickup_lat?.toString() || "",
    pickup_lng: order.pickup_lng?.toString() || "",
    delivery_address: order.delivery_address,
    delivery_lat: order.delivery_lat?.toString() || "",
    delivery_lng: order.delivery_lng?.toString() || "",
    delivery_date: order.delivery_date,
    assigned_agent_id: order.assigned_agent?.id || "",
    delivery_fee: order.delivery_fee,
    delivery_fee_currency: order.delivery_fee_currency,
    cod_amount: order.cod_amount || "",
    cod_currency: order.cod_currency || "",
    payment_method: order.payment_method,
    description: order.description || "",
    instructions: order.instructions || "",
    priority: order.priority,
  };
}

export function toPayload(draft: OrderDraft) {
  const num = (value: string) => (value.trim() === "" ? null : Number(value));
  return {
    customer_phone: draft.customer_phone,
    customer_name: draft.customer_name || null,
    pickup_address: draft.pickup_address,
    pickup_lat: num(draft.pickup_lat),
    pickup_lng: num(draft.pickup_lng),
    delivery_address: draft.delivery_address,
    delivery_lat: num(draft.delivery_lat),
    delivery_lng: num(draft.delivery_lng),
    delivery_date: draft.delivery_date,
    assigned_agent_id: draft.assigned_agent_id || null,
    delivery_fee: draft.delivery_fee,
    delivery_fee_currency: draft.delivery_fee_currency,
    cod_amount: draft.cod_amount.trim() === "" ? null : draft.cod_amount,
    cod_currency: draft.cod_amount.trim() === "" ? null : draft.cod_currency || null,
    payment_method: draft.payment_method,
    description: draft.description || null,
    instructions: draft.instructions || null,
    priority: draft.priority,
    save_addresses: true,
  };
}

export function OrderForm({ initial, onSubmit, submitLabel }: { initial: OrderDraft; onSubmit: (draft: OrderDraft) => Promise<void>; submitLabel?: string }) {
  const { t } = useTranslation();
  const { settings } = useAuth();
  const [draft, setDraft] = useState(initial);
  const [pinTarget, setPinTarget] = useState<"delivery" | "pickup">("delivery");
  const [paste, setPaste] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [readingLink, setReadingLink] = useState(false);
  const [mapFocus, setMapFocus] = useState<{ lat: number; lng: number; token: number } | null>(null);
  const agents = useQuery({
    queryKey: ["agents"],
    queryFn: () => api<{ items: { id: string; full_name: string; approval_status: string; is_active: boolean }[] }>("/api/v1/agents"),
  });
  const lookup = useQuery({
    queryKey: ["lookup", draft.customer_phone],
    enabled: draft.customer_phone.trim().length >= 6,
    queryFn: () => api<{ customer: { name: string | null; addresses: { address_line: string; lat: number | null; lng: number | null; label: string | null }[] } | null }>(`/api/v1/customers/lookup?phone=${encodeURIComponent(draft.customer_phone)}`),
  });

  useEffect(() => setDraft(initial), [initial]);

  function set<K extends keyof OrderDraft>(key: K, value: OrderDraft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function applyPaste(event?: FormEvent) {
    event?.preventDefault();
    if (readingLink) return;
    setReadingLink(true);
    try {
      const text = paste.trim();
      const point = isShortMapLink(text)
        ? await api<{ lat: number; lng: number }>(`/api/v1/maps/resolve?url=${encodeURIComponent(text)}`)
        : parseCoordinates(text);
      if (pinTarget === "delivery") {
        set("delivery_lat", String(point.lat));
        set("delivery_lng", String(point.lng));
      } else {
        set("pickup_lat", String(point.lat));
        set("pickup_lng", String(point.lng));
      }
      setMapFocus({ lat: point.lat, lng: point.lng, token: Date.now() });
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read coordinates");
    } finally {
      setReadingLink(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onSubmit(draft);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the order");
    } finally {
      setSaving(false);
    }
  }

  const center: [number, number] = [
    Number(draft.delivery_lat) || settings?.map.lat || 33.25389,
    Number(draft.delivery_lng) || settings?.map.lng || 35.27167,
  ];
  const points = [
    draft.delivery_lat && draft.delivery_lng
      ? { id: "delivery", lat: Number(draft.delivery_lat), lng: Number(draft.delivery_lng), status: "on_the_way", popup: "Delivery" }
      : null,
    draft.pickup_lat && draft.pickup_lng
      ? { id: "pickup", lat: Number(draft.pickup_lat), lng: Number(draft.pickup_lng), status: "picked_up", popup: "Pickup" }
      : null,
  ].filter(Boolean) as { id: string; lat: number; lng: number; status: string; popup: string }[];

  return (
    <form onSubmit={submit} className="grid gap-4 lg:grid-cols-2">
      <div className="space-y-3">
        <ErrorNote message={error} />
        <Field label={t("phone")}>
          <Input value={draft.customer_phone} onChange={(event) => set("customer_phone", event.target.value)} required />
        </Field>
        {lookup.data?.customer && (
          <div className="rounded-lg bg-slate-50 p-3 text-sm dark:bg-slate-800">
            <div className="font-medium">{lookup.data.customer.name || t("columns.customer")}</div>
            <div className="mt-2 flex flex-wrap gap-2">
              {lookup.data.customer.addresses.map((address) => (
                <button
                  type="button"
                  key={address.address_line}
                  className="rounded-full border px-2 py-1"
                  onClick={() => {
                    set("delivery_address", address.address_line);
                    if (address.lat != null && address.lng != null) {
                      set("delivery_lat", String(address.lat));
                      set("delivery_lng", String(address.lng));
                    }
                  }}
                >
                  {address.label || "address"}: {address.address_line}
                </button>
              ))}
            </div>
          </div>
        )}
        <Field label={t("fullName")}>
          <Input value={draft.customer_name} onChange={(event) => set("customer_name", event.target.value)} />
        </Field>
        <Field label={t("columns.pickup")}>
          <Input value={draft.pickup_address} onChange={(event) => set("pickup_address", event.target.value)} required />
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Pickup latitude">
            <Input value={draft.pickup_lat} onChange={(event) => set("pickup_lat", event.target.value)} />
          </Field>
          <Field label="Pickup longitude">
            <Input value={draft.pickup_lng} onChange={(event) => set("pickup_lng", event.target.value)} />
          </Field>
        </div>
        <Field label={t("columns.delivery")}>
          <Input value={draft.delivery_address} onChange={(event) => set("delivery_address", event.target.value)} required />
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Delivery latitude">
            <Input value={draft.delivery_lat} onChange={(event) => set("delivery_lat", event.target.value)} />
          </Field>
          <Field label="Delivery longitude">
            <Input value={draft.delivery_lng} onChange={(event) => set("delivery_lng", event.target.value)} />
          </Field>
        </div>
        <Field label={t("orders")}>
          <Input type="date" value={draft.delivery_date} onChange={(event) => set("delivery_date", event.target.value)} required />
        </Field>
        <Field label={t("columns.agent")}>
          <Select value={draft.assigned_agent_id} onChange={(event) => set("assigned_agent_id", event.target.value)}>
            <option value="">Unassigned</option>
            {agents.data?.items
              .filter((agent) => agent.approval_status === "approved" && agent.is_active)
              .map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.full_name}
                </option>
              ))}
          </Select>
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label={t("columns.fee")}>
            <Input value={draft.delivery_fee} onChange={(event) => set("delivery_fee", event.target.value)} required />
          </Field>
          <Field label="Currency">
            <Select value={draft.delivery_fee_currency} onChange={(event) => set("delivery_fee_currency", event.target.value)}>
              <option>USD</option>
              <option>LBP</option>
            </Select>
          </Field>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Field label={t("columns.cod")}>
            <Input value={draft.cod_amount} onChange={(event) => set("cod_amount", event.target.value)} />
          </Field>
          <Field label="COD currency">
            <Select value={draft.cod_currency} onChange={(event) => set("cod_currency", event.target.value)}>
              <option value="">—</option>
              <option>USD</option>
              <option>LBP</option>
            </Select>
          </Field>
        </div>
        <Field label={t("columns.method")}>
          <Select value={draft.payment_method} onChange={(event) => set("payment_method", event.target.value)}>
            <option value="cash">Cash</option>
            <option value="card">Card</option>
            <option value="transfer">Transfer</option>
            <option value="whish">Whish</option>
            <option value="omt">OMT</option>
          </Select>
        </Field>
        <Field label="Priority">
          <Select value={draft.priority} onChange={(event) => set("priority", event.target.value)}>
            <option value="low">Low</option>
            <option value="normal">Normal</option>
            <option value="high">High</option>
          </Select>
        </Field>
        <Field label="Description">
          <TextArea value={draft.description} onChange={(event) => set("description", event.target.value)} rows={2} />
        </Field>
        <Field label="Instructions">
          <TextArea value={draft.instructions} onChange={(event) => set("instructions", event.target.value)} rows={2} />
        </Field>
        <Button type="submit" disabled={saving}>
          {saving ? t("loading") : submitLabel || t("save")}
        </Button>
      </div>
      <div className="space-y-3">
        <div className="flex gap-2">
          <Button type="button" variant={pinTarget === "delivery" ? "primary" : "outline"} onClick={() => setPinTarget("delivery")}>
            Pin delivery
          </Button>
          <Button type="button" variant={pinTarget === "pickup" ? "primary" : "outline"} onClick={() => setPinTarget("pickup")}>
            Pin pickup
          </Button>
        </div>
        <div className="h-80 overflow-hidden rounded-xl border border-slate-200">
          <DeliveryMap
            center={center}
            zoom={settings?.map.zoom || 14}
            tileUrl={settings?.tiles.street?.url}
            attribution={settings?.tiles.street?.attribution}
            points={points}
            focus={mapFocus}
            className="h-80"
            onPick={(lat, lng) => {
              if (pinTarget === "delivery") {
                set("delivery_lat", lat.toFixed(6));
                set("delivery_lng", lng.toFixed(6));
              } else {
                set("pickup_lat", lat.toFixed(6));
                set("pickup_lng", lng.toFixed(6));
              }
            }}
          />
        </div>
        <div className="flex gap-2">
          <Input
            value={paste}
            onChange={(event) => setPaste(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                applyPaste();
              }
            }}
            placeholder="33.25389, 35.27167 or a Google Maps link"
          />
          <Button type="button" variant="outline" disabled={readingLink} onClick={() => applyPaste()}>
            {readingLink ? t("loading") : "Paste"}
          </Button>
        </div>
        <p className="text-xs text-slate-500">Coordinates are stored only when an administrator places or pastes them. Addresses are not geocoded automatically.</p>
      </div>
    </form>
  );
}
