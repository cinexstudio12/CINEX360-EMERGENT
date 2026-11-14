import { describeAudience } from "./MarketingLive";
import { recentMonths } from "./AnalyticsLive";

test("audiences are described in plain words", () => {
  expect(describeAudience({})).toBe("All customers");
  expect(describeAudience({ inactive_days: 30, max_inactive_days: 180 })).toBe("no visit for 30+ days (up to 180)");
  expect(describeAudience({ segments: ["VIP", "Regular"], tags: ["Lunch club"] })).toBe("VIP / Regular customers, tagged Lunch club");
  expect(describeAudience({ birthday_within_days: 0 })).toBe("birthday in the next 0 days");
});

test("the report month picker lists the last 12 months, across year ends", () => {
  const m = recentMonths("2026-02-15");
  expect(m).toHaveLength(12);
  expect(m[0]).toEqual(["2026-02", "February 2026"]);
  expect(m[1][0]).toBe("2026-01");
  expect(m[2][0]).toBe("2025-12");
  expect(m[11][0]).toBe("2025-03");
});

test("stock quantities are shown in friendly units", () => {
  const { fmtQty } = require("./InventoryLive");
  expect(fmtQty(2500, "g")).toBe("2.5 kg");
  expect(fmtQty(-1500, "ml")).toBe("-1.5 L");
  expect(fmtQty(300, "ml")).toBe("300 ml");
  expect(fmtQty(12, "pc")).toBe("12 pcs");
  expect(fmtQty(null, "g")).toBe("—");
});
