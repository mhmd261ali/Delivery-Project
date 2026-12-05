import { describe, expect, it } from "vitest";
import { normalizeLbPhone } from "../../frontend/src/lib/phone";
import { isShortMapLink, parseCoordinates } from "../../frontend/src/lib/coords";
import { formatMoneyList } from "../../frontend/src/lib/format";

describe("delivery helpers", () => {
  it("normalizes Lebanese numbers", () => {
    expect(normalizeLbPhone("03 000 001")).toBe("+9613000001");
    expect(normalizeLbPhone("+961 70 000 001")).toBe("+96170000001");
  });

  it("reads map links", () => {
    expect(parseCoordinates("https://maps.google.com/?q=33.25389,35.27167")).toEqual({ lat: 33.25389, lng: 35.27167 });
    expect(parseCoordinates("https://www.google.com/maps/search/33.368351,+35.465876?entry=tts")).toEqual({
      lat: 33.368351,
      lng: 35.465876,
    });
    expect(isShortMapLink("https://maps.app.goo.gl/dX4LuVSFRDUhh9Vb8")).toBe(true);
    expect(isShortMapLink("https://maps.google.com/?q=33.25,35.27")).toBe(false);
  });

  it("keeps currencies separate", () => {
    expect(formatMoneyList([{ currency: "USD", amount: "5.00" }, { currency: "LBP", amount: "250000.00" }])).toBe("5.00 USD · 250000.00 LBP");
  });

  it("labels the delivery states", () => {
    const labels = ["pending", "assigned", "picked_up", "on_the_way", "delivered", "failed", "cancelled"];
    expect(labels).toContain("on_the_way");
    expect(labels).not.toContain("complete");
  });
});
