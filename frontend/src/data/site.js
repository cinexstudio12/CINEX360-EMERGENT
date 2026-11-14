export const PRODUCT_GROUPS = [
  { name: "Customers", items: [["CRM", "/crm"], ["Customer Profiles", "/crm"], ["Segments & Churn", "/crm"], ["Loyalty", "/loyalty"]] },
  { name: "Marketing", items: [["Campaigns", "/marketing"], ["WhatsApp", "/marketing"], ["Email & SMS", "/marketing"], ["Meta Ads", "/ads"], ["Google Ads", "/ads"]] },
  { name: "Insights & Data", items: [["Revenue Analytics", "/analytics"], ["Customer Analytics", "/analytics"], ["Marketing ROI", "/marketing"], ["POS Data Import", "/integrations"], ["Integrations", "/integrations"]] },
];

export const SOLUTIONS = [
  { id: "restaurant", name: "Restaurant", path: "/restaurants", caps: ["CRM", "Loyalty", "WhatsApp Campaigns", "Customer Analytics"], line: "Fill tables, know your regulars and bring them back." },
  { id: "cafe", name: "Café", path: "/cafes", caps: ["Customer CRM", "Loyalty", "Vouchers", "Email & SMS"], line: "Turn morning regulars into members and afternoons into revenue." },
  { id: "bar", name: "Bar", path: "/restaurants", caps: ["CRM", "Loyalty", "Event Campaigns", "Meta Ads"], line: "Keep your crowd coming back, night after night." },
  { id: "bakery", name: "Bakery", path: "/cafes", caps: ["Customer CRM", "Loyalty", "WhatsApp Campaigns", "Analytics"], line: "Know your regulars and give them a reason to come back." },
  { id: "qsr", name: "QSR", path: "/restaurants", caps: ["POS Data Import", "Customer CRM", "Ads", "Analytics"], line: "Know who your regulars are across every channel." },
  { id: "group", name: "Restaurant Group", path: "/multi-outlet", caps: ["Multi-outlet", "Executive Analytics", "CRM", "Marketing"], line: "Compare outlets, share customers and scale what works." },
  { id: "franchise", name: "Franchise", path: "/multi-outlet", caps: ["Multi-outlet", "Brand Marketing", "Reports", "Loyalty"], line: "Consistency for the brand, clarity for every franchisee." },
];

export const FEATURE_PAGES = {
  "/crm": { title: "Customer CRM", module: "customers", seo: "Customer CRM for F&B — Know who your best customers are", problem: "You see transactions, not people.", solution: "Every bill builds a customer profile: visits, spend, segment and marketing consent, from the POS you already use.", result: "See who visits often, who spends most and who hasn't returned — then reach the right people." },
  "/marketing": { title: "Marketing", module: "marketing", seo: "F&B Marketing Hub — Turn customer data into your next sale", problem: "Campaigns go out to everyone and you never know what they brought back.", solution: "Target segments like inactive 30 days or VIPs, send on WhatsApp or email, and see revenue attributed to each campaign.", result: "More repeat orders from the customers you already have." },
  "/ads": { title: "Advertising", module: "ads", seo: "Advertising for F&B — Meta and Google Ads measured against real customers", problem: "Ad spend is a cost you can't connect to customers.", solution: "Bring in Meta and Google ad spend and see the cost of each new customer and the return on every campaign.", result: "Spend where customers come from, pause what doesn't work." },
  "/loyalty": { title: "Loyalty", module: "customers", tab: "loyalty", seo: "Loyalty & Rewards for F&B", problem: "Punch cards get lost. Regulars go unrecognised.", solution: "Points, visits, VIP tiers and birthday rewards, linked to each customer's visits.", result: "Higher visit frequency and a measurable loyalty revenue stream." },
  "/analytics": { title: "Analytics", module: "analytics", seo: "F&B Analytics — Every chart answers a business question", problem: "Dashboards full of charts that don't tell you what to do.", solution: "Clear reports on revenue, customers, marketing and outlets. Each chart answers one question.", result: "Decisions in minutes, not meetings." },
  "/integrations": { title: "Integrations", module: "integrations", seo: "Integrations — POS, ads, messaging and delivery data in one place", problem: "Your sales, customers and marketing live in different systems.", solution: "Import sales from any POS today. Connections to ad accounts, WhatsApp, delivery platforms and Xero are on the way.", result: "One view of your customers and what brings them back. (Integrations simulated in demo.)" },
  "/restaurants": { title: "For Restaurants", module: "home", solution_id: "restaurant", seo: "Cinex360 for Restaurants", problem: "Full tables but thin margins and no view of who your regulars are.", solution: "CRM, loyalty and marketing in one calm workspace, working alongside the POS you already use.", result: "Fill tables on quiet days and keep the guests you already won." },
  "/cafes": { title: "For Cafés", module: "customers", solution_id: "cafe", seo: "Cinex360 for Cafés", problem: "Busy mornings, empty afternoons, and loyalty on paper cards.", solution: "Digital loyalty, vouchers and WhatsApp campaigns built for high-frequency visits.", result: "More members, more afternoons that pay." },
  "/multi-outlet": { title: "For Restaurant Groups", module: "analytics", tab: "outlets", solution_id: "group", seo: "Cinex360 for Multi-outlet & Franchise", problem: "Each outlet reports differently and head office sees it a week late.", solution: "An executive view comparing revenue, retention and marketing per outlet, with shared customers across outlets.", result: "Scale what works at your best outlet to every outlet." },
};

export const INTEGRATION_LOGOS = ["Grab", "foodpanda", "Deliveroo", "Meta", "Instagram", "Facebook", "Google", "WhatsApp", "Xero"];
