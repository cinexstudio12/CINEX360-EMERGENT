import { useEffect } from "react";

export const useSeo = (title, description) => {
  useEffect(() => {
    document.title = title;
    let m = document.querySelector('meta[name="description"]');
    if (!m) { m = document.createElement("meta"); m.name = "description"; document.head.appendChild(m); }
    if (description) m.setAttribute("content", description);
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [title, description]);
};
