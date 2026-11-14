import { captureLinks, PLACEMENT_LABELS } from "./CaptureLive";
import { codeFromScan } from "./CounterLive";

test("each printable placement gets its own tagged sign-up link", () => {
  const links = captureLinks("https://app.test", "abc123", " ig_oct ");
  const table = links.find((l) => l.id === "table");
  expect(table.url).toBe("https://app.test/join/abc123?p=table&ref=ig_oct");
  expect(links.find((l) => l.id === "stamp").url).toBe("https://app.test/stamp/abc123");
  expect(links.find((l) => l.id === "claim").url).toBe("https://app.test/claim/abc123");
  expect(links.find((l) => l.id === "feedback").url).toBe("https://app.test/feedback/abc123");
  expect(new Set(links.map((l) => l.id)).size).toBe(links.length);
});

test("links without a tag have no ref", () => {
  expect(captureLinks("https://app.test", "s", "").find((l) => l.id === "receipt").url).toBe("https://app.test/join/s?p=receipt");
});

test("every placement has a label", () => {
  ["table", "counter", "receipt", "delivery", "poster", "link", "staff", "whatsapp", "wifi"].forEach((p) => expect(PLACEMENT_LABELS[p]).toBeTruthy());
});

test("scanned voucher codes are read, other QR contents ignored", () => {
  expect(codeFromScan(" k7xq2m ")).toBe("K7XQ2M");
  expect(codeFromScan("https://example.com/v/abc")).toBeNull();
  expect(codeFromScan("")).toBeNull();
  expect(codeFromScan(null)).toBeNull();
});
