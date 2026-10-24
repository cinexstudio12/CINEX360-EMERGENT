// Restaurants are in Singapore: show and enter every time in the business's time zone,
// whatever time zone the viewer's computer is set to. Singapore has no daylight saving.
export const BUSINESS_TZ = "Asia/Singapore";
const OFFSET = "+08:00";

// A timestamp, e.g. "9 Apr 2023, 2:24 pm". Pass { year: undefined } etc. to drop parts.
export const fmtDateTime = (iso, opts = {}) =>
  new Date(iso).toLocaleString("en-SG", { timeZone: BUSINESS_TZ, day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", ...opts });

// A calendar date ("2026-10-05") or the date part of a timestamp, e.g. "5 Oct 2026"
export const fmtDate = (iso, opts = {}) => {
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(iso);
  return new Date(dateOnly ? `${iso}T00:00:00Z` : iso).toLocaleDateString("en-SG", {
    timeZone: dateOnly ? "UTC" : BUSINESS_TZ, day: "numeric", month: "short", year: "numeric", ...opts,
  });
};

const parts = (d = new Date()) =>
  Object.fromEntries(new Intl.DateTimeFormat("en-CA", {
    timeZone: BUSINESS_TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(d).map((p) => [p.type, p.value]));

// Today in Singapore as "YYYY-MM-DD" (for date inputs)
export const todayInBusiness = () => { const p = parts(); return `${p.year}-${p.month}-${p.day}`; };

// Now in Singapore as "YYYY-MM-DDTHH:mm" (for datetime-local inputs)
export const nowInBusiness = () => { const p = parts(); return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`; };

// A datetime-local value typed in Singapore time -> ISO timestamp with offset
export const businessLocalToIso = (local) => `${local}:00${OFFSET}`;
