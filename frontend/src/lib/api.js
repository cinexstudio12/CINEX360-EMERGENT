import axios from "axios";

// withCredentials sends the httpOnly session cookie set by /api/auth/*
export const api = axios.create({
  // Empty in production: the API is served from the same domain, under /api
  baseURL: `${process.env.REACT_APP_BACKEND_URL || ""}/api`,
  withCredentials: true,
});

// FastAPI returns `detail` as a string for HTTP errors and as a list for validation errors
export const apiError = (ex, fallback = "Something went wrong. Please try again.") => {
  const d = ex?.response?.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d[0]?.msg) return d[0].msg.replace(/^Value error, /, "");
  return fallback;
};

// Files served by the API (photos): same domain in production, the API's address in local development
export const assetUrl = (path) => (path && path.startsWith("/") ? `${process.env.REACT_APP_BACKEND_URL || ""}${path}` : path);
