import { businessLocalToIso, fmtDate, fmtDateTime, nowInBusiness, todayInBusiness } from "./time";

// These must give Singapore results whatever time zone the test machine uses.

test("timestamps are shown in Singapore time", () => {
  // 02:24 UTC is 10:24 am in Singapore
  expect(fmtDateTime("2023-04-09T02:24:00Z")).toBe("9 Apr 2023, 10:24 am");
  // Late evening UTC is already the next day in Singapore
  expect(fmtDate("2026-10-05T18:30:00Z")).toBe("6 Oct 2026");
});

test("calendar dates are not shifted by time zones", () => {
  expect(fmtDate("2026-10-05")).toBe("5 Oct 2026");
  expect(fmtDate("1990-03-14", { year: undefined })).toBe("14 Mar");
});

test("datetime-local values are read as Singapore time", () => {
  expect(businessLocalToIso("2026-10-05T19:30")).toBe("2026-10-05T19:30:00+08:00");
  expect(new Date(businessLocalToIso("2026-10-05T19:30")).toISOString()).toBe("2026-10-05T11:30:00.000Z");
});

test("today and now use the Singapore calendar", () => {
  jest.useFakeTimers().setSystemTime(new Date("2026-10-26T20:15:00Z")); // 4:15 am on 27 Oct in Singapore
  expect(todayInBusiness()).toBe("2026-10-27");
  expect(nowInBusiness()).toBe("2026-10-27T04:15");
  jest.useRealTimers();
});
