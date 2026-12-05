/** Beijing wall time and byte sizes. No extra libraries. */

export function formatBeijingTime(iso) {
  const text = String(iso || "").trim();
  if (!text) return "";
  if (!text.includes("T") && !text.endsWith("Z") && !/[+-]\d{2}:?\d{2}$/.test(text)) return text;
  const date = new Date(text);
  if (Number.isNaN(date.getTime())) return text;
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  }).formatToParts(date);
  const pick = (type) => {
    const found = parts.find((part) => part.type === type);
    return found ? found.value : "";
  };
  return pick("year") + "-" + pick("month") + "-" + pick("day") + " " + pick("hour") + ":" + pick("minute") + ":" + pick("second");
}

export function formatBytes(bytes) {
  const value = Number(bytes);
  if (!Number.isFinite(value) || value < 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let size = value;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  if (index === 0) return Math.round(size) + " B";
  const shown = (size >= 10 ? size.toFixed(1) : size.toFixed(2)).replace(/\.0+$/, "").replace(/(\.\d)0$/, "$1");
  return shown + " " + units[index];
}
