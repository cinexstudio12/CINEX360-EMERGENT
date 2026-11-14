import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { api } from "@/lib/api";
import { JoinPage, FeedbackPage, UnsubscribePage, deviceFromQuery } from "../PublicPages";

jest.mock("@/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn() },
  apiError: (ex) => ex?.response?.data?.detail || "Something went wrong. Please try again.",
}));
jest.mock("@/components/Qr", () => ({ Qr: () => null }));

global.IS_REACT_ACT_ENVIRONMENT = true;

const INFO = {
  business_name: "Kopi Corner", outlets: [], consent_text: "Yes, send me offers from Kopi Corner.",
  welcome_offer: { title: "10% off your next visit" }, stamps: { enabled: true, target: 6, reward_title: "Free drink" },
  feedback_reward: "S$5 off", whatsapp_link: null,
};

let container, root;
beforeEach(() => {
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
  api.get.mockResolvedValue({ data: INFO });
});
afterEach(() => { act(() => root.unmount()); container.remove(); jest.clearAllMocks(); });

const render = async (path, element, pattern) => {
  await act(async () => {
    root.render(<MemoryRouter initialEntries={[path]}><Routes><Route path={pattern} element={element} /></Routes></MemoryRouter>);
  });
};
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
const type = (el, value) => {
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  setter.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
};

test("join page shows the offer and consent boxes unticked", async () => {
  await render("/join/abc?p=table", <JoinPage />, "/join/:slug");
  expect(api.get).toHaveBeenCalledWith("/public/abc");
  expect($("join-headline").textContent).toBe("Get 10% off your next visit");
  expect($("public-consent-text").textContent).toBe(INFO.consent_text);
  ["whatsapp", "sms", "email"].forEach((c) => expect($(`public-consent-${c}`).checked).toBe(false));
});

test("join sends placement, tag and only the consents ticked, then shows the voucher", async () => {
  api.post.mockResolvedValue({ data: { first_name: "Mei", new_member: true, message: null,
    voucher: { code: "K7XQ2M", title: "10% off your next visit", status: "active", expires_at: "2026-11-30T00:00:00Z", token: "t1" } } });
  await render("/join/abc?p=receipt&ref=ig_oct", <JoinPage />, "/join/:slug");
  await act(async () => { type($("public-phone"), "9123 4567"); $("public-consent-whatsapp").click(); });
  await act(async () => { $("join-submit").click(); });
  expect(api.post).toHaveBeenCalledWith("/public/abc/join", expect.objectContaining({
    phone: "9123 4567", placement: "receipt", ref: "ig_oct", consents: ["whatsapp"], email: null }));
  expect($("voucher-code").textContent).toBe("K7XQ2M");
});

test("unknown placements fall back to link", async () => {
  api.post.mockResolvedValue({ data: { voucher: null, message: "Welcome back!" } });
  await render("/join/abc?p=nonsense", <JoinPage />, "/join/:slug");
  await act(async () => { type($("public-phone"), "91234567"); });
  await act(async () => { $("join-submit").click(); });
  expect(api.post.mock.calls[0][1].placement).toBe("link");
  expect($("join-message").textContent).toBe("Welcome back!");
});

test("a bad link shows a friendly message", async () => {
  api.get.mockRejectedValue({ response: { status: 404 } });
  await render("/join/nope", <JoinPage />, "/join/:slug");
  expect($("public-not-found")).not.toBeNull();
});

test("feedback needs a rating before sending", async () => {
  await render("/feedback/abc", <FeedbackPage />, "/feedback/:slug");
  await act(async () => { $("feedback-submit").click(); });
  expect(api.post).not.toHaveBeenCalled();
  expect($("public-error").textContent).toMatch(/Tap a star/);
  api.post.mockResolvedValue({ data: { thanks: true, voucher: null } });
  await act(async () => { $("feedback-star-4").click(); });
  await act(async () => { $("feedback-submit").click(); });
  expect(api.post).toHaveBeenCalledWith("/public/abc/feedback", expect.objectContaining({ rating: 4, phone: null }));
  expect($("feedback-done")).not.toBeNull();
});

test("unsubscribing needs a click, not just opening the link", async () => {
  api.post.mockResolvedValue({ data: { business_name: "Kopi Corner", channel: "email" } });
  await render("/unsubscribe/tok123", <UnsubscribePage />, "/unsubscribe/:token");
  expect(api.post).not.toHaveBeenCalled();
  await act(async () => { $("unsubscribe-confirm").click(); });
  expect(api.post).toHaveBeenCalledWith("/public/unsubscribe", { token: "tok123" });
  expect($("unsubscribe-done").textContent).toMatch(/Kopi Corner/);
});

test("device details are read from each WiFi brand's portal URL", () => {
  const unifi = deviceFromQuery(new URLSearchParams("id=aa:bb&ap=cc:dd&t=123&url=http%3A%2F%2Fx.com&ssid=Guest"));
  expect(unifi).toMatchObject({ mac: "aa:bb", ap: "cc:dd", ssid: "Guest", redirect_url: "http://x.com" });
  const omada = deviceFromQuery(new URLSearchParams("clientMac=AA-BB&apMac=CC-DD&ssidName=Cafe&radioId=1&site=Default&redirectUrl=http%3A%2F%2Fy.com"));
  expect(omada).toMatchObject({ mac: "AA-BB", ap: "CC-DD", ssid: "Cafe", radio_id: "1", site: "Default", redirect_url: "http://y.com" });
  const opennds = deviceFromQuery(new URLSearchParams("tok=abc&redir=http%3A%2F%2Fz.com&gatewayaddress=192.168.1.1:2050"));
  expect(opennds).toMatchObject({ token: "abc", gateway: "192.168.1.1:2050", redirect_url: "http://z.com" });
  expect(deviceFromQuery(new URLSearchParams("")).mac).toBeUndefined();
});
