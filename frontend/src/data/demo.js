export const BUSINESS = { name: "Sora Kitchen", owner: "Sarah", currency: "S$" };

export const OUTLETS = [
  { id: "all", name: "All Outlets", share: 1 },
  { id: "orchard", name: "Orchard", share: 0.42 },
  { id: "marina", name: "Marina Bay", share: 0.35 },
  { id: "bugis", name: "Bugis", share: 0.23 },
];

export const DATE_RANGES = [
  { id: "today", label: "Today", factor: 1 },
  { id: "yesterday", label: "Yesterday", factor: 0.89 },
  { id: "7d", label: "7 Days", factor: 6.8 },
  { id: "30d", label: "30 Days", factor: 29.2 },
];

// Base = all outlets, today. revenue = orders × AOV; ROAS = marketing revenue ÷ ad spend
export const BASE_KPI = {
  revenue: 8420,
  orders: 327,
  aov: 25.75,
  returningPct: 41,
  marketingRevenue: 2860,
  adSpend: 420,
  profit: 2190,
  newCustomers: 64,
};

export const KPI_CHANGES = { revenue: 8.4, orders: 6.1, aov: 2.2, returningPct: 3.0, marketingRevenue: 14.2, adSpend: -4.5, roas: 19.6, profit: 9.1 };

export const CHANNELS = [
  { id: "dinein", name: "Dine-in", share: 0.38, margin: 0.31, color: "#F2DA8A" },
  { id: "grab", name: "GrabFood", share: 0.22, margin: 0.18, color: "#D4AF37" },
  { id: "panda", name: "foodpanda", share: 0.14, margin: 0.17, color: "#B8962E" },
  { id: "web", name: "Website", share: 0.1, margin: 0.34, color: "#FFFFFF" },
  { id: "qr", name: "QR Order", share: 0.08, margin: 0.33, color: "#A7A7A7" },
  { id: "takeaway", name: "Takeaway", share: 0.05, margin: 0.3, color: "#737373" },
  { id: "deliveroo", name: "Deliveroo", share: 0.03, margin: 0.19, color: "#4a4a4a" },
];

export const HOURLY = [
  ["8am", 4], ["9am", 9], ["10am", 14], ["11am", 22], ["12pm", 48], ["1pm", 52], ["2pm", 30], ["3pm", 14],
  ["4pm", 11], ["5pm", 19], ["6pm", 36], ["7pm", 41], ["8pm", 27],
].map(([h, o]) => ({ hour: h, orders: o }));

export const TREND_7D = [
  { day: "Mon", revenue: 7210, orders: 281 }, { day: "Tue", revenue: 6890, orders: 268 }, { day: "Wed", revenue: 7560, orders: 294 },
  { day: "Thu", revenue: 7940, orders: 309 }, { day: "Fri", revenue: 9120, orders: 352 }, { day: "Sat", revenue: 10480, orders: 404 }, { day: "Sun", revenue: 8420, orders: 327 },
];

export const CUSTOMERS = [
  { id: "c1", name: "Sarah Lim", phone: "+65 9123 4567", email: "sarah.lim@example.com", lastVisit: "4 days ago", visits: 18, spend: 846, aov: 47, fav: "Truffle Pasta", channel: "Dine-in", points: 846, campaign: "Weekend Brunch", segment: "VIP", outlet: "orchard" },
  { id: "c2", name: "Marcus Tan", phone: "+65 8234 5678", email: "marcus.t@example.com", lastVisit: "Yesterday", visits: 31, spend: 1240, aov: 40, fav: "Truffle Burger", channel: "GrabFood", points: 1240, campaign: "Loyalty Double Points", segment: "High Spender", outlet: "marina" },
  { id: "c3", name: "Priya Nair", phone: "+65 9345 6789", email: "priya.n@example.com", lastVisit: "2 days ago", visits: 7, spend: 212, aov: 30, fav: "Iced Latte", channel: "Website", points: 212, campaign: "—", segment: "Regular", outlet: "bugis" },
  { id: "c4", name: "Daniel Wong", phone: "+65 8456 7890", email: "d.wong@example.com", lastVisit: "38 days ago", visits: 9, spend: 318, aov: 35, fav: "Chicken Burger", channel: "foodpanda", points: 318, campaign: "20% Comeback", segment: "At Risk", outlet: "orchard" },
  { id: "c5", name: "Aisha Rahman", phone: "+65 9567 8901", email: "aisha.r@example.com", lastVisit: "Today", visits: 1, spend: 26, aov: 26, fav: "Caesar Salad", channel: "QR", points: 26, campaign: "—", segment: "New", outlet: "marina" },
  { id: "c6", name: "Kevin Ong", phone: "+65 8678 9012", email: "kevin.o@example.com", lastVisit: "74 days ago", visits: 4, spend: 142, aov: 36, fav: "Buffalo Wings", channel: "Dine-in", points: 142, campaign: "20% Comeback", segment: "Lost", outlet: "bugis" },
  { id: "c7", name: "Mei Ling Chua", phone: "+65 9789 0123", email: "meiling@example.com", lastVisit: "6 days ago", visits: 22, spend: 968, aov: 44, fav: "Ribeye Steak", channel: "Dine-in", points: 968, campaign: "VIP Tasting", segment: "VIP", outlet: "orchard" },
  { id: "c8", name: "Ravi Kumar", phone: "+65 8890 1234", email: "ravi.k@example.com", lastVisit: "3 days ago", visits: 12, spend: 384, aov: 32, fav: "Truffle Fries", channel: "Website", points: 384, campaign: "Weekend Brunch", segment: "Regular", outlet: "bugis" },
];
export const SEGMENTS = ["All", "New", "Regular", "VIP", "At Risk", "Lost", "High Spender"];
export const TIMELINE = [
  { type: "Dine-in", text: "Dinner at Orchard · Truffle Pasta, Iced Latte", when: "4 days ago", amount: 29.8 },
  { type: "Reward redeemed", text: "S$5 reward applied", when: "4 days ago" },
  { type: "Campaign clicked", text: "Weekend Brunch · WhatsApp", when: "9 days ago" },
  { type: "GrabFood", text: "Truffle Burger ×2, Truffle Fries", when: "12 days ago", amount: 47.7 },
  { type: "Website", text: "Truffle Pasta, Burnt Cheesecake", when: "20 days ago", amount: 32.8 },
];

export const CAMPAIGN_KPI = { revenue: 18640, reached: 4820, conversion: 7.4, repeatRevenue: 11230, roi: 5.2 };
export const CAMPAIGNS = [
  { id: "cp1", name: "20% Comeback Offer", audience: "Inactive 30+ days", channel: "WhatsApp", sent: 1240, orders: 112, revenue: 3920, status: "Live" },
  { id: "cp2", name: "Weekend Brunch", audience: "Regular customers", channel: "Email", sent: 2180, orders: 164, revenue: 6480, status: "Live" },
  { id: "cp3", name: "VIP Tasting Night", audience: "VIP customers", channel: "WhatsApp", sent: 186, orders: 58, revenue: 4120, status: "Completed" },
  { id: "cp4", name: "Birthday Treat", audience: "Birthday this month", channel: "WhatsApp", sent: 214, orders: 71, revenue: 2340, status: "Scheduled" },
];
export const AUDIENCES = [
  { id: "inactive", label: "Customers inactive 30 days", size: 126, potential: 2800 },
  { id: "vip", label: "VIP customers", size: 48, potential: 2100 },
  { id: "birthday", label: "Birthday this month", size: 73, potential: 1450 },
  { id: "first", label: "First-time customers", size: 212, potential: 3200 },
  { id: "high", label: "High spenders", size: 61, potential: 2600 },
  { id: "item", label: "Ordered Truffle Pasta", size: 158, potential: 1900 },
];
export const OFFERS = ["20% comeback offer", "Free dessert with mains", "S$5 off next order", "Double loyalty points", "Chef's tasting invite"];
export const MKT_CHANNELS = ["WhatsApp", "Email", "SMS"];

export const ADS = [
  { id: "meta", name: "Meta Ads", spend: 6240, revenue: 31820, conversions: 1124, impressions: 412000, clicks: 9860 },
  { id: "google", name: "Google Ads", spend: 3180, revenue: 19410, conversions: 702, impressions: 186000, clicks: 6120 },
];
export const AD_OBJECTIVES = ["Get Orders", "Restaurant Visits", "Awareness", "Retarget Customers"];

export const MULTI_OUTLET = [
  { name: "Orchard", revenue: 103400, orders: 4020, aov: 25.72, profit: 27900, retention: 44, roas: 7.1 },
  { name: "Marina Bay", revenue: 86100, orders: 3340, aov: 25.78, profit: 21500, retention: 41, roas: 6.4 },
  { name: "Bugis", revenue: 56600, orders: 2210, aov: 25.61, profit: 13600, retention: 37, roas: 6.2 },
  { name: "Tampines", revenue: 41200, orders: 1680, aov: 24.52, profit: 8900, retention: 33, roas: 5.1 },
];

export const INTEGRATIONS = [
  { cat: "Delivery", items: ["GrabFood", "foodpanda", "Deliveroo"] },
  { cat: "Advertising", items: ["Meta Ads", "Google Ads"] },
  { cat: "Messaging", items: ["WhatsApp Business", "Email", "SMS"] },
  { cat: "Accounting", items: ["Xero"] },
];
export const INTEGRATION_DESC = {
  Delivery: "Bring delivery orders and payouts in as sales.",
  Advertising: "Attribute ad spend to new customers and revenue.",
  Messaging: "Send campaigns to customers who have opted in.",
  Accounting: "Read the daily sales your POS already syncs to Xero.",
};
export const ACTIONS = [
  { id: "a1", title: "Bring back 126 customers", body: "126 customers haven't visited in 30 days.", metric: "Potential revenue", value: "S$2,800", cta: "Create Campaign", target: "marketing" },
  { id: "a2", title: "Reward your 42 VIPs", body: "They visited 10+ times this quarter and make up 31% of revenue.", metric: "VIP revenue", value: "S$18,400", cta: "See VIPs", target: "customers" },
  { id: "a3", title: "Shift S$200 to Meta retargeting", body: "Meta brings new customers at half the cost of Google this month.", metric: "Cost per new customer", value: "S$4.10", cta: "Open Ads", target: "ads" },
  { id: "a4", title: "Capture more customers at the counter", body: "Only 38% of yesterday's bills were linked to a customer.", metric: "Bills with a customer", value: "38%", cta: "View Customers", target: "customers" },
];

export const LOYALTY = { members: 2184, repeatVisits: 2.7, redeemed: 1312, revenue: 61400, memberShare: 38 };
