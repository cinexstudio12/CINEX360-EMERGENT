import { labelOf, resolveModule, workspaceAllowed } from "./workspaceNav";
import { groupByWeek } from "./modules/CalendarLive";
import { editTarget, scoreTone, scoreWord } from "./modules/TodayLive";
import { postText } from "./modules/ContentLive";
import { nice, STEPS } from "./modules/OnboardingLive";
import { assetUrl } from "@/lib/api";

const owner = { role: "owner" };
const staff = { role: "staff" };

test("old module names lead to their new screens", () => {
  expect(resolveModule("home", null, owner)).toEqual(["today", null]);
  expect(resolveModule("capture", null, owner)).toEqual(["diners", "capture"]);
  expect(resolveModule("marketing", null, owner)).toEqual(["diners", "campaigns"]);
  expect(resolveModule("analytics", null, owner)).toEqual(["results", "analytics"]);
  expect(resolveModule("capture", "wifi", owner)).toEqual(["diners", "wifi"]); // keeps a specific tab
  expect(resolveModule("nonsense", "x", owner)).toEqual(["today", null]);
  expect(resolveModule("onboarding", null, owner)).toEqual(["onboarding", null]);
});

test("staff only reach Diners and Settings", () => {
  expect(workspaceAllowed(staff, "diners") && workspaceAllowed(staff, "settings")).toBe(true);
  expect(workspaceAllowed(staff, "today") || workspaceAllowed(staff, "content")).toBe(false);
  expect(resolveModule("home", null, staff)).toEqual(["diners", "counter"]);
  expect(resolveModule("results", null, staff)).toEqual(["diners", "counter"]);
  expect(workspaceAllowed(owner, "today")).toBe(true);
  expect(labelOf("diners")).toBe("Diners");
  expect(labelOf("pos")).toBe("POS data");
});

test("calendar items are grouped by week starting Monday", () => {
  const weeks = groupByWeek([
    { date: "2026-11-01", key: "a" }, { date: "2026-11-02", key: "b" }, { date: "2026-11-02", key: "c" }, { date: "2026-11-09", key: "d" },
  ]);
  expect(weeks.map((w) => w.key)).toEqual(["2026-10-26", "2026-11-02", "2026-11-09"]);
  expect(weeks[1].days).toEqual([{ date: "2026-11-02", items: [{ date: "2026-11-02", key: "b" }, { date: "2026-11-02", key: "c" }] }]);
});

test("Edit on a Today action opens the right screen", () => {
  expect(editTarget({ kind: "festival_post" })).toEqual(["content", "posts"]);
  expect(editTarget({ kind: "review_reply" })).toEqual(["reviews", null]);
  expect(editTarget({ kind: "winback" })).toEqual(["diners", "campaigns"]);
  expect(editTarget({ kind: "navigate", payload: { module: "diners", tab: "capture" } })).toEqual(["diners", "capture"]);
});

test("score wording", () => {
  expect([scoreWord(null), scoreWord(30), scoreWord(50), scoreWord(80)]).toEqual(["Not enough data yet", "Needs attention", "Growing", "Strong"]);
  expect([scoreTone(null), scoreTone(80)]).toEqual(["muted", "ok"]);
});

test("post text for copying to Instagram", () => {
  expect(postText({ caption: "Happy Deepavali!", hashtags: ["Deepavali", "SGFood"] })).toBe("Happy Deepavali!\n\n#Deepavali #SGFood");
  expect(postText({ caption: "Hi", hashtags: [] })).toBe("Hi");
});

test("onboarding labels and steps", () => {
  expect(nice("office_workers")).toBe("Office workers");
  expect(STEPS).toHaveLength(5);
});

test("photo links point at the API when it runs separately", () => {
  const before = process.env.REACT_APP_BACKEND_URL;
  process.env.REACT_APP_BACKEND_URL = "http://localhost:8001";
  expect(assetUrl("/api/media/f/abc.jpg")).toBe("http://localhost:8001/api/media/f/abc.jpg");
  process.env.REACT_APP_BACKEND_URL = "";
  expect(assetUrl("/api/media/f/abc.jpg")).toBe("/api/media/f/abc.jpg");
  expect(assetUrl("https://cdn.example/x.jpg")).toBe("https://cdn.example/x.jpg");
  process.env.REACT_APP_BACKEND_URL = before;
});
