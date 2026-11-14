import { apiError } from "./api";

const fail = (detail) => ({ response: { data: { detail } } });

test("uses the server's message for HTTP errors", () => {
  expect(apiError(fail("Incorrect email or password"))).toBe("Incorrect email or password");
});

test("uses the first validation message, without pydantic's prefix", () => {
  expect(apiError(fail([{ msg: "Value error, Add a phone number or an email" }]))).toBe("Add a phone number or an email");
});

test("falls back when there's no usable message", () => {
  expect(apiError(new Error("Network Error"))).toBe("Something went wrong. Please try again.");
  expect(apiError(fail(null), "Couldn't load customers.")).toBe("Couldn't load customers.");
});
