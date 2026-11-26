import { act } from "react";
import { createRoot } from "react-dom/client";
import { api } from "@/lib/api";
import PosAutoImports, { squareState, SQUARE_RESULTS } from "./PosAutoImports";

const mockNotify = jest.fn();
jest.mock("../DemoContext", () => ({ useDemo: () => ({ notify: mockNotify }) }));
jest.mock("@/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn(), put: jest.fn(), delete: jest.fn() },
  apiError: (ex) => ex?.response?.data?.detail || "Something went wrong. Please try again.",
}));

global.IS_REACT_ACT_ENVIRONMENT = true;

const square = (config, extra = {}) => ({ id: "s1", kind: "square", name: "Square", enabled: true, create_customers: true, outlet_id: "o1",
  last_status: null, last_message: null, last_run_at: null, config, ...extra });
const CONNECTED = square({ oauth: true, environment: "production", merchant_id: "M1", merchant_name: "Kopi Corner", access_token_set: true, refresh_token_set: true });

let container, root, replies;
beforeEach(() => {
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
  replies = { "/pos/sources": [], "/pos/square/status": { configured: true, environment: "production" } };
  api.get.mockImplementation((url) => (url in replies ? Promise.resolve({ data: replies[url] }) : Promise.reject(new Error(url))));
  api.post.mockResolvedValue({ data: {} });
});
afterEach(() => { act(() => root.unmount()); container.remove(); jest.clearAllMocks(); window.history.replaceState(null, "", "/"); });

const render = async () => { await act(async () => { root.render(<PosAutoImports />); }); };
const $ = (id) => container.querySelector(`[data-testid="${id}"]`);
const click = async (el) => { await act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); }); };

test("connection states", () => {
  expect(squareState(square({ access_token_set: true, environment: "production" }))).toBe("pasted");
  expect(squareState(CONNECTED)).toBe("connected");
  expect(squareState(square({ ...CONNECTED.config, reconnect_needed: true }))).toBe("reconnect");
  expect(squareState(square(CONNECTED.config, { last_status: "reconnect" }))).toBe("reconnect");
  expect(squareState(square({ oauth: true, access_token_set: false }))).toBe("disconnected");
});

test("Connect with Square, with the pasted-token form behind Advanced", async () => {
  await render();
  await click($("pos-add-square"));
  const btn = $("pos-square-connect-btn");
  expect(btn.disabled).toBe(false);
  expect($("pos-square-not-setup")).toBeNull();
  expect($("pos-add-token")).toBeNull();
  await click($("pos-square-advanced"));
  expect($("pos-add-token")).not.toBeNull();
});

test("Connect is disabled and says so when Square isn't set up", async () => {
  replies["/pos/square/status"] = { configured: false, environment: "production" };
  await render();
  await click($("pos-add-square"));
  expect($("pos-square-connect-btn").disabled).toBe(true);
  expect($("pos-square-not-setup").textContent).toMatch(/isn't set up yet/);
});

test("a connected source shows the merchant and Disconnect", async () => {
  replies["/pos/sources"] = [CONNECTED];
  await render();
  expect($("pos-square-status").textContent).toBe("Connected to Kopi Corner · all locations");
  expect($("pos-square-reconnect")).toBeNull();
  await click($("pos-square-disconnect"));
  expect(api.post).toHaveBeenCalledWith("/pos/sources/s1/disconnect");
});

test("a source that needs reconnecting says so and offers Reconnect", async () => {
  replies["/pos/sources"] = [square({ ...CONNECTED.config, reconnect_needed: true }, { last_status: "reconnect", last_message: "Reconnect Square: refused" })];
  await render();
  expect(container.textContent).toMatch(/Reconnect needed/);
  expect($("pos-square-reconnect").textContent).toMatch(/Reconnect/);
  expect($("pos-square-disconnect")).toBeNull();
});

test("the result from Square is shown and removed from the address", async () => {
  window.history.replaceState(null, "", "/?m=pos&t=auto&square=denied");
  await render();
  expect(mockNotify).toHaveBeenCalledWith(SQUARE_RESULTS.denied);
  expect(window.location.search).toBe("?m=pos&t=auto");
});
