import * as D from "@/data/demo";

// Mock service adapters. Each returns demo data; swap implementations (e.g. GrabFoodAPIService) without touching UI.
const outletShare = (outletId) => (D.OUTLETS.find((o) => o.id === outletId) || D.OUTLETS[0]).share;
const rangeFactor = (rangeId) => (D.DATE_RANGES.find((r) => r.id === rangeId) || D.DATE_RANGES[0]).factor;

export const fmt = {
  money: (n, digits = 0) => `S$${Number(n).toLocaleString("en-SG", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`,
  int: (n) => Math.round(n).toLocaleString("en-SG"),
  pct: (n, digits = 1) => `${Number(n).toFixed(digits)}%`,
  delta: (n) => `${n >= 0 ? "+" : ""}${Number(n).toFixed(1)}%`,
};

export const analyticsService = {
  kpis(outletId = "all", rangeId = "today") {
    const s = outletShare(outletId) * rangeFactor(rangeId);
    const k = D.BASE_KPI;
    const orders = Math.round(k.orders * s);
    const revenue = Math.round(orders * k.aov);
    const marketingRevenue = Math.round(k.marketingRevenue * s);
    const adSpend = Math.round(k.adSpend * s);
    return {
      revenue, orders, aov: k.aov, returningPct: k.returningPct + (outletId === "orchard" ? 3 : outletId === "bugis" ? -4 : 0),
      marketingRevenue, adSpend, roas: adSpend ? marketingRevenue / adSpend : 0,
      profit: Math.round(k.profit * s), newCustomers: Math.round(k.newCustomers * s), changes: D.KPI_CHANGES,
    };
  },
  channels(outletId = "all", rangeId = "today") {
    const { revenue, orders } = this.kpis(outletId, rangeId);
    return D.CHANNELS.map((c) => ({ ...c, revenue: Math.round(revenue * c.share), orders: Math.round(orders * c.share), profit: Math.round(revenue * c.share * c.margin) }));
  },
  trend() { return D.TREND_7D; },
  hourly() { return D.HOURLY; },
  newVsReturning(outletId = "all", rangeId = "today") {
    const k = this.kpis(outletId, rangeId);
    const returning = Math.round(k.orders * (k.returningPct / 100));
    return [{ name: "Returning", value: returning }, { name: "New", value: k.orders - returning }];
  },
  insights() {
    return [
      { text: "GrabFood orders are up 18% this week, but direct website orders have the highest profit margin.", action: "See Recommendation", target: "analytics" },
      { text: "Weekday 2–5 PM traffic is 23% below your weekly average across all outlets.", action: "Launch afternoon offer", target: "marketing" },
    ];
  },
  multiOutlet() { return D.MULTI_OUTLET; },
  opportunities() { return D.OPPORTUNITIES; },
  actions() { return D.ACTIONS; },
};

export const posService = {
  menu() { return D.MENU; },
  categories() { return ["Popular", "Mains", "Drinks", "Desserts", "Sides"]; },
  byCategory(cat) { return cat === "Popular" ? D.POPULAR_IDS.map((id) => D.MENU.find((m) => m.id === id)) : D.MENU.filter((m) => m.cat === cat); },
  tables() { return D.TABLES; },
  async pay() { return new Promise((r) => setTimeout(() => r({ ok: true, ref: `PAY-${Math.floor(1000 + Math.random() * 9000)}` }), 1400)); },
};

export const ordersService = {
  list(outletId = "all") { return D.ORDERS.filter((o) => outletId === "all" || o.outlet === outletId); },
  next(status) { return { new: "preparing", preparing: "ready", ready: "completed" }[status] || status; },
};

export const deliveryService = { platforms() { return D.DELIVERY; } };

export const customerService = {
  list(outletId = "all") { return D.CUSTOMERS.filter((c) => outletId === "all" || c.outlet === outletId); },
  segments() { return D.SEGMENTS; },
  timeline() { return D.TIMELINE; },
  loyalty() { return D.LOYALTY; },
};

export const marketingService = {
  kpis() { return D.CAMPAIGN_KPI; },
  campaigns() { return D.CAMPAIGNS; },
  audiences() { return D.AUDIENCES; },
  offers() { return D.OFFERS; },
  channels() { return D.MKT_CHANNELS; },
  generateMessage({ audience, offer, channel }) {
    const a = D.AUDIENCES.find((x) => x.id === audience);
    const greeting = channel === "Email" ? "Hi {first_name}," : "Hey {first_name} 👋";
    const hooks = { inactive: "it's been a while — we've kept your favourite table warm.", vip: "as one of our most valued guests, you get first access.", birthday: "happy birthday month from all of us at Sora Kitchen!", first: "thanks for trying Sora Kitchen — here's a reason to come back.", high: "we've saved something special for our top guests.", item: "since you loved our Truffle Pasta, the chef has something new for you." };
    return `${greeting} ${hooks[audience] || hooks.inactive}\n\nEnjoy ${offer.toLowerCase()} at any Sora Kitchen outlet until Sunday. Show this message or order online with code SORA${(a?.size || 20) % 100}.\n\nSee you soon — Sora Kitchen`;
  },
};
export const whatsappService = { send: async (payload) => ({ ok: true, channel: "WhatsApp", simulated: true, ...payload }) };

const adsBase = (id) => D.ADS.find((a) => a.id === id);
const adMetrics = (a) => ({ ...a, roas: a.revenue / a.spend, cpo: a.spend / a.conversions, ctr: (a.clicks / a.impressions) * 100 });
export const metaAdsService = { metrics: () => adMetrics(adsBase("meta")) };
export const googleAdsService = { metrics: () => adMetrics(adsBase("google")) };
export const tiktokAdsService = { metrics: () => adMetrics(adsBase("tiktok")) };
export const adsService = {
  all() { return D.ADS.map(adMetrics); },
  objectives() { return D.AD_OBJECTIVES; },
  estimate(budget, objective) {
    const mult = { "Get Orders": 5.2, "Restaurant Visits": 4.1, Awareness: 2.4, "Retarget Customers": 7.6 }[objective] || 5;
    return { reach: Math.round(budget * 310), orders: Math.round((budget * mult) / 26), revenue: Math.round(budget * mult) };
  },
};

export const socialService = {
  platforms() { return D.SOCIAL.platforms; },
  posts() { return D.SOCIAL.posts; },
  caption(topic) { return `${topic} ✨ Slow mornings, golden crusts and the kind of coffee that makes you stay a little longer. Find us at Orchard, Marina Bay and Bugis.\n\n#SoraKitchen #SingaporeFood #SGCafe #TruffleEverything`; },
  imageIdea(topic) { return `Overhead shot of ${topic.toLowerCase()} on dark slate, warm side lighting, a hand reaching in with a fork, steam visible. Keep the brand gold accent in a napkin or cutlery detail.`; },
  recommendation() { return "Reels featuring behind-the-scenes kitchen content generated 2.4× higher engagement this month."; },
};

export const reviewsService = {
  list() { return D.REVIEWS; },
  reply(r) {
    if (r.sentiment === "Positive") return `Thank you so much, ${r.author.split(" ")[0]}! We're thrilled you enjoyed your visit. Our team will be delighted to hear this — see you again soon at Sora Kitchen.`;
    if (r.sentiment === "Neutral") return `Thanks for the honest feedback, ${r.author.split(" ")[0]}. We're glad you enjoyed the food and we're reviewing our delivery packaging so fries arrive crisp. We'd love another chance to get it right.`;
    return `We're truly sorry about your experience, ${r.author.split(" ")[0]}. This isn't the standard we hold ourselves to. Our outlet manager would like to make it right — please reach us at hello@sorakitchen.sg and we'll take care of you personally.`;
  },
};

export const menuService = {
  matrix() {
    const avgQty = D.MENU.reduce((s, m) => s + m.qty30, 0) / D.MENU.length;
    const avgMargin = D.MENU.reduce((s, m) => s + (m.price - m.cost) / m.price, 0) / D.MENU.length;
    return D.MENU.map((m) => {
      const margin = (m.price - m.cost) / m.price;
      const pop = m.qty30 >= avgQty;
      const cls = pop && margin >= avgMargin ? "Stars" : pop ? "Workhorses" : margin >= avgMargin ? "Puzzles" : "Low Performers";
      return { ...m, margin, revenue: m.qty30 * m.price, cls, popularity: Math.round((m.qty30 / 634) * 100) };
    });
  },
  recommendations() {
    return ["Truffle Pasta has high margin but low visibility. Consider moving it higher on the menu.", "Chicken Burger sells well but has below-average margin. Review portion cost or price by S$1."];
  },
};

export const inventoryService = { list() { return D.INVENTORY; } };
export const reservationsService = { list() { return D.RESERVATIONS; } };
export const staffService = { list() { return D.STAFF; }, permissions() { return D.PERMISSIONS; }, rolePerms() { return D.ROLE_PERMS; } };
export const competitorService = {
  list() { return D.COMPETITORS; },
  opportunity() { return "Three nearby competitors are promoting weekday lunch offers. Your weekday 2–5 PM traffic is below your weekly average."; },
};
export const integrationsService = { categories() { return D.INTEGRATIONS; }, desc(cat) { return D.INTEGRATION_DESC[cat]; } };
export const paymentsService = { methods() { return ["Cash", "Card", "PayNow", "Wallet"]; } };
export const accountingService = { summary() { return { sales: 8420, cogs: 2780, labour: 1960, rent: 890, other: 600, profit: 2190 }; } };

export const aiService = {
  suggestions() {
    return ["Why did sales drop yesterday?", "Which customers should I target?", "Which menu item should I promote?", "How are my Meta Ads performing?", "Which outlet performed best?", "What should I do today to increase sales?"];
  },
  answer(q) {
    const s = q.toLowerCase();
    const meta = metaAdsService.metrics();
    if (s.includes("drop") || s.includes("yesterday")) return { text: "Yesterday's revenue fell 11%, mainly because dine-in orders between 2–5 PM decreased. Delivery remained stable.", actions: ["Launch afternoon offer", "Target inactive customers", "Promote high-margin item"], buttons: [["Create Campaign", "marketing"], ["View Customers", "customers"], ["See Analysis", "analytics"]] };
    if (s.includes("customer")) return { text: "126 customers haven't ordered in 30+ days and 48 VIPs are due for a visit. Together they represent an estimated S$4,900 in near-term revenue.", actions: ["Send a 20% comeback offer on WhatsApp", "Invite VIPs to a tasting night"], buttons: [["Create Campaign", "marketing"], ["View Customers", "customers"]] };
    if (s.includes("menu") || s.includes("promote")) return { text: "Truffle Pasta has a 74% margin and a 4.9 rating but ranks 7th in volume. Promoting it could add an estimated S$1,900/month.", actions: ["Move it to the top of the menu", "Feature it in this week's Instagram reel"], buttons: [["View Menu", "menu"], ["Create Post", "social"]] };
    if (s.includes("meta") || s.includes("ads")) return { text: `Meta Ads delivered ${fmt.money(meta.revenue)} on ${fmt.money(meta.spend)} spend this month — a ${meta.roas.toFixed(1)}x ROAS with ${fmt.money(meta.cpo, 2)} cost per order. Retargeting is your strongest audience.`, actions: ["Shift 20% of budget to retargeting", "Pause the awareness campaign"], buttons: [["Open Ads", "ads"], ["See Analysis", "analytics"]] };
    if (s.includes("outlet")) return { text: "Orchard performed best this month with S$103,400 revenue and 44% retention. Tampines has the lowest retention (33%) and ROAS (5.1x).", actions: ["Replicate Orchard's loyalty push at Tampines"], buttons: [["Compare Outlets", "analytics"]] };
    return { text: "Three things would move today's number: an afternoon offer for 2–5 PM, a WhatsApp nudge to 126 inactive customers, and promoting Truffle Pasta.", actions: ["Launch afternoon offer", "Target inactive customers", "Promote high-margin item"], buttons: [["Create Campaign", "marketing"], ["View Customers", "customers"], ["See Analysis", "analytics"]] };
  },
};
