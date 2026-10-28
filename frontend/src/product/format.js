// Display helpers. Currency and time zone always come from the outlet.
// There is no fallback currency.

export function formatMoney(amount, currency) {
  if (amount === null || amount === undefined || amount === "") return "—";
  if (!currency) return `${amount} (currency not set)`;
  const number = Number(amount);
  if (Number.isNaN(number)) return `${amount} ${currency}`;
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(number);
  } catch {
    return `${amount} ${currency}`;
  }
}

export function formatWhen(iso, timeZone) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
      ...(timeZone ? { timeZone } : {}),
    }).format(date);
  } catch {
    return iso;
  }
}

export function greeting(timeZone) {
  let hour;
  try {
    const formatted = new Intl.DateTimeFormat("en-GB", {
      hour: "numeric",
      hourCycle: "h23",
      ...(timeZone ? { timeZone } : {}),
    }).format(new Date());
    hour = Number(formatted);
  } catch {
    hour = new Date().getHours();
  }
  if (Number.isNaN(hour)) return "Hello";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function rateLabel(rate) {
  if (!rate) return "No WhatsApp marketing rate is configured for this outlet.";
  return `${rate.rate} ${rate.currency} per marketing message, from ${rate.effective_from}`;
}
