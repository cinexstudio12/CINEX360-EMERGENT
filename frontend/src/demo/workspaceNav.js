// Signed-in workspace navigation: the seven main screens, a few extra tools, and where older module names now live.

export const WORKSPACE_NAV = [
  ["today", "Today"], ["calendar", "Calendar"], ["content", "Content"], ["diners", "Diners"],
  ["reviews", "Reviews"], ["results", "Results"], ["settings", "Settings"],
];
export const WORKSPACE_MORE = [["pos", "POS data"], ["inventory", "Inventory"], ["integrations", "Integrations"]];

// Older module names (links in emails, notifications and buttons) -> [screen, section]
export const ALIASES = {
  home: ["today", null], counter: ["diners", "counter"], customers: ["diners", "customers"], capture: ["diners", "capture"],
  marketing: ["diners", "campaigns"], analytics: ["results", "analytics"], ads: ["results", "ads"],
};

// Staff record visits and look after customers; everything else is for owners and managers
const STAFF_SCREENS = ["diners", "settings"];
export const STAFF_DINER_SECTIONS = ["counter", "customers"];

export const workspaceAllowed = (user, id) => user?.role !== "staff" || STAFF_SCREENS.includes(id);

export const labelOf = (id) =>
  [...WORKSPACE_NAV, ...WORKSPACE_MORE].find(([m]) => m === id)?.[1] || (id === "onboarding" ? "Your profile" : "Today");

// Where a requested module/tab should actually go for this user
export const resolveModule = (module, tab, user) => {
  let [m, t] = ALIASES[module] ? [ALIASES[module][0], tab || ALIASES[module][1]] : [module || "today", tab];
  const known = m === "onboarding" || [...WORKSPACE_NAV, ...WORKSPACE_MORE].some(([id]) => id === m);
  if (!known) [m, t] = ["today", null];
  if (user?.role === "staff" && !workspaceAllowed(user, m)) [m, t] = ["diners", "counter"];
  return [m, t];
};
