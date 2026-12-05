import { useEffect } from "react";
import { MapContainer, TileLayer, useMap, ZoomControl } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "leaflet.markercluster/dist/MarkerCluster.css";
import "leaflet.markercluster/dist/MarkerCluster.Default.css";
import "leaflet.markercluster";
import "leaflet.heat";
import { STATUS_COLOR } from "../../lib/format";

export type MapPoint = {
  id: string;
  lat: number;
  lng: number;
  status: string;
  popup: string;
};

function markerIcon(status: string) {
  const color = STATUS_COLOR[status] || "#64748b";
  return L.divIcon({
    className: "",
    html: `<span style="display:block;width:16px;height:16px;border-radius:999px;background:${color};border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.35)"></span>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8],
    popupAnchor: [0, -10],
  });
}

function FlyTo({ lat, lng, token }: { lat: number; lng: number; token: number }) {
  const map = useMap();
  useEffect(() => {
    if (!token) return;
    const point: L.LatLngExpression = [lat, lng];
    let width = 0;
    let height = 0;
    const apply = (animate: boolean) => {
      map.invalidateSize({ pan: false });
      const box = map.getContainer().getBoundingClientRect();
      width = box.width;
      height = box.height;
      const zoom = Math.max(map.getZoom(), 16);
      if (animate) map.flyTo(point, zoom, { duration: 0.45 });
      else map.setView(point, zoom, { animate: false });
    };
    apply(true);
    const observer = new ResizeObserver(() => {
      const box = map.getContainer().getBoundingClientRect();
      if (Math.abs(box.width - width) < 2 && Math.abs(box.height - height) < 2) return;
      apply(false);
    });
    observer.observe(map.getContainer());
    return () => observer.disconnect();
  }, [token, lat, lng, map]);
  return null;
}

function Layers({
  points,
  heatmap,
  onPick,
  fitToken,
}: {
  points: MapPoint[];
  heatmap: boolean;
  onPick?: (lat: number, lng: number) => void;
  fitToken: number;
}) {
  const map = useMap();
  useEffect(() => {
    const cluster = (L as unknown as { markerClusterGroup: () => L.LayerGroup }).markerClusterGroup();
    points.forEach((point) => {
      const marker = L.marker([point.lat, point.lng], { icon: markerIcon(point.status) });
      marker.bindPopup(point.popup);
      cluster.addLayer(marker);
    });
    map.addLayer(cluster);
    let heat: L.Layer | null = null;
    if (heatmap && points.length) {
      const heatLayer = (L as unknown as { heatLayer: (data: number[][], options: object) => L.Layer }).heatLayer(
        points.map((point) => [point.lat, point.lng, 0.7]),
        { radius: 28, blur: 18 },
      );
      heat = heatLayer;
      map.addLayer(heatLayer);
    }
    return () => {
      map.removeLayer(cluster);
      if (heat) map.removeLayer(heat);
    };
  }, [map, points, heatmap]);

  useEffect(() => {
    if (!fitToken || points.length === 0) return;
    const fit = () => {
      map.invalidateSize();
      const bounds = L.latLngBounds(points.map((point) => [point.lat, point.lng] as [number, number]));
      map.fitBounds(bounds.pad(0.25), { maxZoom: 16 });
    };
    const frame = requestAnimationFrame(fit);
    const observer = new ResizeObserver(() => fit());
    observer.observe(map.getContainer());
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [fitToken, map, points]);

  useEffect(() => {
    if (!onPick) return;
    const handler = (event: L.LeafletMouseEvent) => onPick(event.latlng.lat, event.latlng.lng);
    map.on("click", handler);
    return () => {
      map.off("click", handler);
    };
  }, [map, onPick]);
  return null;
}

export function DeliveryMap({
  center,
  zoom,
  tileUrl,
  attribution,
  points,
  heatmap = false,
  onPick,
  fitToken = 0,
  focus = null,
  zoomPosition = "topleft",
  className = "h-[420px]",
}: {
  center: [number, number];
  zoom: number;
  tileUrl?: string | null;
  attribution?: string;
  points: MapPoint[];
  heatmap?: boolean;
  onPick?: (lat: number, lng: number) => void;
  fitToken?: number;
  focus?: { lat: number; lng: number; token: number } | null;
  zoomPosition?: "topleft" | "topright" | "bottomleft" | "bottomright";
  className?: string;
}) {
  if (!tileUrl) {
    return (
      <div className={`${className} grid place-items-center rounded-xl border border-dashed border-slate-300 p-6 text-sm text-slate-500`}>
        Map tiles are not configured. Set TILE_URL to an OpenStreetMap-compatible provider.
      </div>
    );
  }
  return (
    <MapContainer center={center} zoom={zoom} className={className} scrollWheelZoom zoomControl={false}>
      <ZoomControl position={zoomPosition} />
      <TileLayer url={tileUrl} attribution={attribution || ""} />
      <Layers points={points} heatmap={heatmap} onPick={onPick} fitToken={fitToken} />
      {focus ? <FlyTo lat={focus.lat} lng={focus.lng} token={focus.token} /> : null}
    </MapContainer>
  );
}
