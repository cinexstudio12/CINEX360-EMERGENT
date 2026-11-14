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
  actions() { return D.ACTIONS; },
};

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
export const adsService = {
  all() { return D.ADS.map(adMetrics); },
  objectives() { return D.AD_OBJECTIVES; },
  estimate(budget, objective) {
    const mult = { "Get Orders": 5.2, "Restaurant Visits": 4.1, Awareness: 2.4, "Retarget Customers": 7.6 }[objective] || 5;
    return { reach: Math.round(budget * 310), orders: Math.round((budget * mult) / 26), revenue: Math.round(budget * mult) };
  },
};

export const integrationsService = { categories() { return D.INTEGRATIONS; }, desc(cat) { return D.INTEGRATION_DESC[cat]; } };

