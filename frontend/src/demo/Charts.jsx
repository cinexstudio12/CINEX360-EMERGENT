import { Area, AreaChart, Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const tip = { contentStyle: { background: "#111", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 10, fontSize: 12, color: "#fff" }, labelStyle: { color: "#a7a7a7" }, cursor: { fill: "rgba(255,255,255,0.04)" } };
const axis = { tick: { fill: "#737373", fontSize: 11 }, axisLine: false, tickLine: false };
const money = (v) => `S$${Number(v).toLocaleString()}`;

export const TrendChart = ({ data, dataKey = "revenue", height = 220 }) => (
  <ResponsiveContainer width="100%" height={height}>
    <AreaChart data={data} margin={{ left: -10, right: 4, top: 8 }}>
      <defs><linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#D4AF37" stopOpacity={0.35} /><stop offset="100%" stopColor="#D4AF37" stopOpacity={0} /></linearGradient></defs>
      <XAxis dataKey="day" {...axis} /><YAxis {...axis} tickFormatter={(v) => (v >= 1000 ? `${v / 1000}k` : v)} width={44} />
      <Tooltip {...tip} formatter={(v) => (dataKey === "revenue" ? money(v) : v)} />
      <Area type="monotone" dataKey={dataKey} stroke="#E5C76B" strokeWidth={2} fill="url(#gold)" />
    </AreaChart>
  </ResponsiveContainer>
);

export const BarsChart = ({ data, xKey, yKey, height = 220, colorKey, formatter = money }) => (
  <ResponsiveContainer width="100%" height={height}>
    <BarChart data={data} margin={{ left: -10, right: 4, top: 8 }} barCategoryGap="28%">
      <XAxis dataKey={xKey} {...axis} interval={0} /><YAxis {...axis} tickFormatter={(v) => (v >= 1000 ? `${v / 1000}k` : v)} width={44} />
      <Tooltip {...tip} formatter={(v) => formatter(v)} />
      <Bar dataKey={yKey} radius={[6, 6, 0, 0]}>{data.map((d, i) => <Cell key={i} fill={colorKey ? d[colorKey] : i === 0 ? "#E5C76B" : "#3a3a3a"} />)}</Bar>
    </BarChart>
  </ResponsiveContainer>
);

export const Donut = ({ data, height = 220, colors = ["#D4AF37", "#2e2e2e", "#E5C76B", "#555"] }) => (
  <ResponsiveContainer width="100%" height={height}>
    <PieChart>
      <Pie data={data} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="88%" paddingAngle={3} stroke="none">{data.map((d, i) => <Cell key={i} fill={d.color || colors[i % colors.length]} />)}</Pie>
      <Tooltip {...tip} />
    </PieChart>
  </ResponsiveContainer>
);

export const Legend = ({ data }) => (
  <ul className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs">
    {data.map((d) => <li key={d.name} className="flex items-center justify-between gap-2"><span className="flex items-center gap-2 text-[var(--text-2)]"><span className="h-2 w-2 rounded-full" style={{ background: d.color }} />{d.name}</span><span className="num">{d.label}</span></li>)}
  </ul>
);
