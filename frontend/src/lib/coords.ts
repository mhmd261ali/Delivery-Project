export function isShortMapLink(raw: string): boolean {
  try {
    const url = new URL(raw.trim());
    const host = url.hostname.toLowerCase();
    if (url.protocol !== "https:") return false;
    if (host === "maps.app.goo.gl") return true;
    return host === "goo.gl" && url.pathname.startsWith("/maps/");
  } catch {
    return false;
  }
}

export function parseCoordinates(raw: string): { lat: number; lng: number } {
  let text = raw.trim();
  if (!text) throw new Error("Paste coordinates or a map link");
  try {
    text = decodeURIComponent(text);
  } catch {
    /* keep the original text when it is not percent-encoded */
  }
  const at = text.match(/@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/);
  if (at) return check(Number(at[1]), Number(at[2]));
  const bang = text.match(/!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)/);
  if (bang) return check(Number(bang[1]), Number(bang[2]));
  const search = text.match(/\/maps\/search\/(-?\d+(?:\.\d+)?),\s*\+?(-?\d+(?:\.\d+)?)/);
  if (search) return check(Number(search[1]), Number(search[2]));
  if (text.startsWith("http://") || text.startsWith("https://")) {
    const url = new URL(text);
    const query = url.searchParams.get("q") || url.searchParams.get("query") || url.searchParams.get("ll") || url.searchParams.get("destination");
    if (query) return parseCoordinates(query);
  }
  const pair = text.match(/(-?\d+(?:\.\d+)?)\s*[, ]\s*\+?(-?\d+(?:\.\d+)?)/);
  if (!pair) throw new Error("Could not read latitude and longitude");
  return check(Number(pair[1]), Number(pair[2]));
}

function check(lat: number, lng: number) {
  if (!Number.isFinite(lat) || !Number.isFinite(lng) || lat < -90 || lat > 90 || lng < -180 || lng > 180) {
    throw new Error("Coordinates are out of range");
  }
  return { lat, lng };
}
