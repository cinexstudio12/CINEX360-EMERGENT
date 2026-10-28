// The marketing site and the owner app share this. An empty env var used to
// produce the URL "undefined/api", so local runs fall back to the API on port 8000.
export const API_ORIGIN = process.env.REACT_APP_BACKEND_URL || "http://localhost:8000";
export const API = `${API_ORIGIN}/api`;
