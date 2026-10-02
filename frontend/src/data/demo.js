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

export const MENU = [
  { id: "m1", name: "Truffle Burger", price: 18.9, cat: "Mains", cost: 6.8, qty30: 412, rating: 4.8, img: "photo-1568901346375-23c9450c58cd", mods: ["Add bacon +2.00", "Extra cheese +1.50", "No onions"] },
  { id: "m2", name: "Truffle Pasta", price: 22.9, cat: "Mains", cost: 5.9, qty30: 186, rating: 4.9, img: "photo-1621996346565-e3dbc646d9a9", mods: ["Add chicken +4.00", "Extra parmesan +1.50", "Gluten-free +2.00"] },
  { id: "m3", name: "Chicken Burger", price: 15.9, cat: "Mains", cost: 7.1, qty30: 398, rating: 4.5, img: "photo-1606755962773-d324e0a13086", mods: ["Spicy", "Add egg +1.50"] },
  { id: "m4", name: "Ribeye Steak", price: 38.9, cat: "Mains", cost: 15.2, qty30: 94, rating: 4.7, img: "photo-1600891964092-4316c288032e", mods: ["Rare", "Medium", "Well done"] },
  { id: "m5", name: "Caesar Salad", price: 14.9, cat: "Mains", cost: 4.2, qty30: 142, rating: 4.3, img: "photo-1512621776951-a57141f2eefd", mods: ["Add chicken +4.00", "No croutons"] },
  { id: "m6", name: "Truffle Fries", price: 9.9, cat: "Sides", cost: 2.1, qty30: 521, rating: 4.7, img: "photo-1573080496219-bb080dd4f877", mods: ["Extra parmesan +1.00", "Large +3.00"] },
  { id: "m7", name: "Buffalo Wings", price: 12.9, cat: "Sides", cost: 4.6, qty30: 203, rating: 4.4, img: "photo-1527477396000-e27163b481c2", mods: ["Mild", "Hot", "Extra hot"] },
  { id: "m8", name: "Iced Latte", price: 6.9, cat: "Drinks", cost: 1.3, qty30: 634, rating: 4.6, img: "photo-1541167760496-1628856ab772", mods: ["Oat milk +1.00", "Less ice", "Less sugar"] },
  { id: "m9", name: "Yuzu Iced Tea", price: 5.9, cat: "Drinks", cost: 0.9, qty30: 412, rating: 4.5, img: "photo-1556679343-c7306c1976bc", mods: ["Less sugar", "No ice"] },
  { id: "m10", name: "Fresh Lemonade", price: 5.5, cat: "Drinks", cost: 1.1, qty30: 118, rating: 4.1, img: "photo-1523677011781-c91d1bbe2f9e", mods: ["Sparkling", "Mint"] },
  { id: "m11", name: "Burnt Cheesecake", price: 9.9, cat: "Desserts", cost: 2.4, qty30: 276, rating: 4.8, img: "photo-1578985545062-69928b1d9587", mods: ["Add berries +2.00"] },
  { id: "m12", name: "Tiramisu", price: 10.9, cat: "Desserts", cost: 3.9, qty30: 88, rating: 4.2, img: "photo-1571877227200-a0d98ea607e9", mods: ["Extra cocoa"] },
];
export const POPULAR_IDS = ["m1", "m6", "m8", "m3", "m11", "m9"];
export const imgUrl = (id, w = 400) => `https://images.unsplash.com/${id}?auto=format&fit=crop&w=${w}&q=70`;

export const ORDERS = [
  { id: "GF-2381", channel: "GrabFood", items: [["Truffle Burger", 2], ["Truffle Fries", 1]], total: 34.8, status: "new", time: "2 min ago", outlet: "orchard", station: "Kitchen" },
  { id: "DI-1044", channel: "Dine-in", items: [["Ribeye Steak", 1], ["Caesar Salad", 1], ["Iced Latte", 2]], total: 67.6, status: "new", time: "4 min ago", outlet: "marina", table: "T4", station: "Kitchen" },
  { id: "FP-7729", channel: "foodpanda", items: [["Chicken Burger", 1], ["Yuzu Iced Tea", 1]], total: 21.8, status: "new", time: "5 min ago", outlet: "bugis", station: "Kitchen" },
  { id: "WB-0912", channel: "Website", items: [["Truffle Pasta", 2], ["Burnt Cheesecake", 1]], total: 55.7, status: "preparing", time: "9 min ago", outlet: "orchard", station: "Kitchen" },
  { id: "QR-3310", channel: "QR", items: [["Buffalo Wings", 1], ["Iced Latte", 1], ["Fresh Lemonade", 1]], total: 25.3, status: "preparing", time: "11 min ago", outlet: "marina", table: "T2", station: "Bar" },
  { id: "SW-5581", channel: "Swiggy", items: [["Truffle Fries", 2], ["Yuzu Iced Tea", 2]], total: 31.6, status: "preparing", time: "12 min ago", outlet: "bugis", station: "Kitchen" },
  { id: "ZM-2207", channel: "Zomato", items: [["Chicken Burger", 2]], total: 31.8, status: "ready", time: "16 min ago", outlet: "orchard", station: "Kitchen" },
  { id: "TA-0441", channel: "Takeaway", items: [["Tiramisu", 2], ["Iced Latte", 1]], total: 28.7, status: "ready", time: "18 min ago", outlet: "marina", station: "Dessert" },
  { id: "DI-1043", channel: "Dine-in", items: [["Truffle Burger", 1], ["Truffle Fries", 1], ["Burnt Cheesecake", 2]], total: 48.6, status: "completed", time: "26 min ago", outlet: "bugis", table: "T7", station: "Kitchen" },
  { id: "GF-2379", channel: "GrabFood", items: [["Truffle Pasta", 1], ["Fresh Lemonade", 1]], total: 28.4, status: "completed", time: "31 min ago", outlet: "orchard", station: "Kitchen" },
  { id: "DI-1042", channel: "Dine-in", items: [["Yuzu Iced Tea", 2], ["Burnt Cheesecake", 1]], total: 21.7, status: "completed", time: "40 min ago", outlet: "marina", table: "T1", station: "Dessert" },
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
export const MKT_CHANNELS = ["WhatsApp", "Email", "SMS", "Push"];

export const ADS = [
  { id: "meta", name: "Meta Ads", spend: 6240, revenue: 31820, conversions: 1124, impressions: 412000, clicks: 9860 },
  { id: "google", name: "Google Ads", spend: 3180, revenue: 19410, conversions: 702, impressions: 186000, clicks: 6120 },
  { id: "tiktok", name: "TikTok Ads", spend: 1480, revenue: 5920, conversions: 218, impressions: 298000, clicks: 4210 },
];
export const AD_OBJECTIVES = ["Get Orders", "Restaurant Visits", "Awareness", "Retarget Customers"];

export const SOCIAL = {
  platforms: [
    { id: "ig", name: "Instagram", followers: 12400, reach: 86200, engagement: 4.8, clicks: 1840, visits: 3210 },
    { id: "fb", name: "Facebook", followers: 8900, reach: 41300, engagement: 2.1, clicks: 920, visits: 1180 },
    { id: "tt", name: "TikTok", followers: 6100, reach: 142000, engagement: 7.9, clicks: 2210, visits: 2860 },
  ],
  posts: [
    { id: "p1", day: 2, platform: "Instagram", title: "Truffle Pasta reel — behind the scenes", status: "Published" },
    { id: "p2", day: 4, platform: "TikTok", title: "Kitchen rush at 12pm", status: "Published" },
    { id: "p3", day: 8, platform: "Facebook", title: "Weekend brunch is back", status: "Scheduled" },
    { id: "p4", day: 11, platform: "Instagram", title: "Meet our head chef", status: "Scheduled" },
    { id: "p5", day: 15, platform: "TikTok", title: "Burnt cheesecake ASMR", status: "Draft" },
    { id: "p6", day: 19, platform: "Instagram", title: "Marina Bay sunset seats", status: "Scheduled" },
    { id: "p7", day: 24, platform: "Facebook", title: "Loyalty: double points week", status: "Draft" },
  ],
};

export const REVIEWS = [
  { id: "r1", source: "Google", author: "Jasmine K.", rating: 5, text: "The truffle pasta is unreal. Service at Orchard was attentive and quick even on a Friday night.", sentiment: "Positive", answered: false, when: "2h ago" },
  { id: "r2", source: "GrabFood", author: "Wei Jie", rating: 3, text: "Food was good but the fries arrived soggy. Packaging could be better for delivery.", sentiment: "Neutral", answered: false, when: "5h ago" },
  { id: "r3", source: "Tripadvisor", author: "Thomas R.", rating: 2, text: "Waited 40 minutes for mains at Marina Bay during lunch. Burger was great, wait was not.", sentiment: "Negative", answered: false, when: "Yesterday" },
  { id: "r4", source: "Facebook", author: "Nurul H.", rating: 5, text: "Birthday dinner was perfect. Loved the complimentary cheesecake.", sentiment: "Positive", answered: true, when: "Yesterday" },
  { id: "r5", source: "Google", author: "Alex P.", rating: 4, text: "Great coffee, cozy Bugis outlet. Would love more vegetarian mains.", sentiment: "Positive", answered: true, when: "2 days ago" },
  { id: "r6", source: "foodpanda", author: "Siti A.", rating: 1, text: "Order arrived missing the drinks. Refund took a while.", sentiment: "Negative", answered: false, when: "3 days ago" },
];

export const INVENTORY = [
  { name: "Wagyu beef patties", stock: "42 pcs", usage: "38 / day", cost: 4.2, reorder: 60, supplier: "Prime Meats SG", status: "Low Stock" },
  { name: "Black truffle oil", stock: "2.4 L", usage: "0.6 L / day", cost: 48, reorder: 2, supplier: "Fine Foods Co", status: "OK" },
  { name: "Avocado", stock: "18 kg", usage: "3 kg / day", cost: 9.5, reorder: 6, supplier: "Fresh Farm", status: "High Waste" },
  { name: "Brioche buns", stock: "0", usage: "70 / day", cost: 0.8, reorder: 80, supplier: "Bakers Lane", status: "Out of Stock" },
  { name: "Oat milk", stock: "26 L", usage: "9 L / day", cost: 3.9, reorder: 12, supplier: "Barista Supply", status: "OK" },
  { name: "Cream cheese", stock: "9 kg", usage: "2.5 kg / day", cost: 11, reorder: 8, supplier: "Dairy Direct", status: "Low Stock" },
  { name: "Chicken thigh", stock: "34 kg", usage: "12 kg / day", cost: 7.8, reorder: 20, supplier: "Prime Meats SG", status: "OK" },
];

export const TABLES = [
  { id: "T1", seats: 2, status: "Occupied", guests: 2, since: "48 min", bill: 61.2, order: "DI-1042" },
  { id: "T2", seats: 4, status: "Occupied", guests: 3, since: "22 min", bill: 25.3, order: "QR-3310" },
  { id: "T3", seats: 4, status: "Available" },
  { id: "T4", seats: 6, status: "Occupied", guests: 5, since: "10 min", bill: 67.6, order: "DI-1044" },
  { id: "T5", seats: 2, status: "Reserved", guests: 2, note: "7:30 PM · Mei Ling" },
  { id: "T6", seats: 4, status: "Billing", guests: 4, since: "71 min", bill: 148.4, order: "DI-1041" },
  { id: "T7", seats: 8, status: "Available" },
  { id: "T8", seats: 2, status: "Available" },
  { id: "T9", seats: 4, status: "Reserved", guests: 4, note: "8:00 PM · Birthday" },
  { id: "T10", seats: 6, status: "Available" },
];

export const RESERVATIONS = [
  { id: "rs1", time: "12:00", customer: "Priya Nair", party: 2, table: "T1", status: "Seated", notes: "Window seat" },
  { id: "rs2", time: "12:30", customer: "Daniel Wong", party: 4, table: "T3", status: "Arrived", notes: "" },
  { id: "rs3", time: "13:00", customer: "Ravi Kumar", party: 3, table: "T2", status: "Confirmed", notes: "Allergic to nuts" },
  { id: "rs4", time: "19:30", customer: "Mei Ling Chua", party: 2, table: "T5", status: "Confirmed", notes: "Anniversary" },
  { id: "rs5", time: "20:00", customer: "Aisha Rahman", party: 4, table: "T9", status: "Confirmed", notes: "Birthday cake" },
  { id: "rs6", time: "20:30", customer: "Kevin Ong", party: 2, table: "—", status: "Cancelled", notes: "" },
  { id: "rs7", time: "Yesterday 19:00", customer: "Walk-in hold", party: 6, table: "T7", status: "No-show", notes: "" },
];

export const STAFF = [
  { name: "Sarah Chen", role: "Manager", outlet: "Orchard", shift: "09:00 – 18:00", hours: 42, sales: 0, orders: 0 },
  { name: "Jonathan Lee", role: "Cashier", outlet: "Orchard", shift: "11:00 – 20:00", hours: 38, sales: 4120, orders: 162 },
  { name: "Farah Ismail", role: "Server", outlet: "Marina Bay", shift: "12:00 – 21:00", hours: 36, sales: 3860, orders: 118 },
  { name: "Wei Lun", role: "Kitchen", outlet: "Marina Bay", shift: "10:00 – 19:00", hours: 40, sales: 0, orders: 214 },
  { name: "Grace Tan", role: "Cashier", outlet: "Bugis", shift: "11:00 – 20:00", hours: 34, sales: 2210, orders: 94 },
  { name: "Arjun Pillai", role: "Kitchen", outlet: "Bugis", shift: "10:00 – 19:00", hours: 40, sales: 0, orders: 171 },
];
export const PERMISSIONS = ["View reports", "Apply discounts", "Void orders", "Edit menu", "Manage staff", "Run campaigns"];
export const ROLE_PERMS = { Manager: [1, 1, 1, 1, 1, 1], Cashier: [0, 1, 0, 0, 0, 0], Server: [0, 0, 0, 0, 0, 0], Kitchen: [0, 0, 0, 1, 0, 0] };

export const MULTI_OUTLET = [
  { name: "Orchard", revenue: 103400, orders: 4020, aov: 25.72, profit: 27900, retention: 44, roas: 7.1 },
  { name: "Marina Bay", revenue: 86100, orders: 3340, aov: 25.78, profit: 21500, retention: 41, roas: 6.4 },
  { name: "Bugis", revenue: 56600, orders: 2210, aov: 25.61, profit: 13600, retention: 37, roas: 6.2 },
  { name: "Tampines", revenue: 41200, orders: 1680, aov: 24.52, profit: 8900, retention: 33, roas: 5.1 },
];

export const DELIVERY = [
  { name: "GrabFood", revenue: 12480, orders: 438, commission: 30, cancel: 2.1, prep: 14 },
  { name: "foodpanda", revenue: 8940, orders: 329, commission: 30, cancel: 2.8, prep: 15 },
  { name: "Deliveroo", revenue: 3210, orders: 118, commission: 28, cancel: 1.9, prep: 13 },
  { name: "Swiggy", revenue: 1840, orders: 71, commission: 25, cancel: 3.4, prep: 16 },
  { name: "Zomato", revenue: 1560, orders: 62, commission: 25, cancel: 3.1, prep: 16 },
  { name: "Uber Eats", revenue: 980, orders: 39, commission: 30, cancel: 2.6, prep: 14 },
  { name: "DoorDash", revenue: 620, orders: 24, commission: 30, cancel: 4.2, prep: 17 },
];

export const COMPETITORS = [
  { name: "Your Restaurant", you: true, rating: 4.6, reviews: 1284, price: "$$", cuisine: "Modern Western", peak: "12–2 PM, 7–9 PM", promo: "—", x: 50, y: 52 },
  { name: "Competitor A", dist: "220m", rating: 4.3, reviews: 842, price: "$$", cuisine: "Italian", peak: "12–3 PM", promo: "Weekday lunch set S$15", x: 36, y: 38 },
  { name: "Competitor B", dist: "480m", rating: 4.5, reviews: 1910, price: "$$$", cuisine: "Steakhouse", peak: "7–10 PM", promo: "Weekday lunch 1-for-1", x: 68, y: 30 },
  { name: "Competitor C", dist: "760m", rating: 4.1, reviews: 523, price: "$", cuisine: "Burgers", peak: "12–2 PM, 6–8 PM", promo: "Lunch combo S$9.90", x: 74, y: 70 },
];

export const INTEGRATIONS = [
  { cat: "Delivery", items: ["GrabFood", "foodpanda", "Swiggy", "Zomato", "Deliveroo", "Uber Eats", "DoorDash"] },
  { cat: "Advertising", items: ["Meta Ads", "Google Ads", "TikTok Ads"] },
  { cat: "Social", items: ["Instagram", "Facebook", "TikTok"] },
  { cat: "Communication", items: ["WhatsApp Business", "Email"] },
  { cat: "Payments", items: ["Stripe", "PayNow", "Adyen", "Razorpay"] },
  { cat: "Accounting", items: ["Xero", "QuickBooks"] },
  { cat: "Commerce", items: ["Shopify", "WooCommerce"] },
  { cat: "Reviews", items: ["Google Business Profile", "Tripadvisor", "Facebook"] },
];
export const INTEGRATION_DESC = {
  Delivery: "Pull orders, menus and payouts into one order hub.",
  Advertising: "Attribute ad spend to real orders and revenue.",
  Social: "Schedule posts and track reach from one calendar.",
  Communication: "Send campaigns and transactional messages.",
  Payments: "Accept and reconcile payments across channels.",
  Accounting: "Sync daily sales and costs to your books.",
  Commerce: "Connect online stores and merchandise sales.",
  Reviews: "Aggregate reviews and respond from one inbox.",
};

export const ACTIONS = [
  { id: "a1", title: "Bring back 126 customers", body: "126 customers haven't ordered in 30 days.", metric: "Potential revenue", value: "S$2,800", cta: "Create Campaign", target: "marketing" },
  { id: "a2", title: "Promote Truffle Pasta", body: "High margin + strong ratings + low visibility.", metric: "Margin", value: "74%", cta: "Create Promotion", target: "menu" },
  { id: "a3", title: "Reduce wasted avocado stock", body: "Usage is below forecast for the third week.", metric: "Estimated excess inventory", value: "S$340", cta: "View Inventory", target: "inventory" },
  { id: "a4", title: "Reply to 3 unanswered reviews", body: "Two are negative and visible on Google and Tripadvisor.", metric: "Response rate", value: "68%", cta: "Open Reviews", target: "reviews" },
];

export const OPPORTUNITIES = [
  { name: "Inactive customers", value: 2800, note: "126 customers · 30+ days" },
  { name: "Menu opportunities", value: 1900, note: "Reposition 3 high-margin items" },
  { name: "Delivery opportunities", value: 2300, note: "Shift 8% of GrabFood to direct" },
  { name: "Ad opportunities", value: 1650, note: "Scale Meta retargeting" },
  { name: "Loyalty opportunities", value: 1400, note: "Convert 90 regulars to members" },
  { name: "Poor-performing hours", value: 1500, note: "Weekday 2–5 PM" },
  { name: "Upsell opportunities", value: 900, note: "Dessert attach rate 11% → 18%" },
];

export const LOYALTY = { members: 2184, repeatVisits: 2.7, redeemed: 1312, revenue: 61400, memberShare: 38 };
