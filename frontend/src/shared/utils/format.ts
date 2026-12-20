/**
 * Shared Vietnamese number & currency formatting helpers.
 * Uses dot thousand separators (e.g. 1.500.000) and comma decimals (e.g. 1.500.000,50)
 * without ever converting Decimal strings through IEEE-754 binary floats.
 */

const VI_INT_FMT = new Intl.NumberFormat("vi-VN");

export function formatNumberVi(value: number | string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "0";
  if (typeof value === "number") {
    return Number.isFinite(value) ? VI_INT_FMT.format(value) : String(value);
  }
  const raw = value.trim();
  const match = raw.match(/^(-?)(\d+)(?:\.(\d+))?$/);
  if (!match) return raw;
  const [, sign, intPart, decPart] = match;
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  if (!decPart || /^0+$/.test(decPart)) {
    return `${sign}${grouped}`;
  }
  const trimmedDec = decPart.replace(/0+$/, "");
  return `${sign}${grouped},${trimmedDec}`;
}

/**
 * Exact string-based decimal summation (no IEEE-754 float drift) for totals rows.
 */
export function sumDecimalStrings(values: Array<string | number | null | undefined>): string {
  let maxScale = 0;
  const parsed: Array<{ sign: bigint; intStr: string; fracStr: string }> = [];

  for (const v of values) {
    if (v === null || v === undefined || v === "") continue;
    const raw = String(v).trim();
    const m = raw.match(/^(-?)(\d+)(?:\.(\d+))?$/);
    if (!m) continue;
    const sign = m[1] === "-" ? -1n : 1n;
    const intStr = m[2];
    const fracStr = m[3] ?? "";
    if (fracStr.length > maxScale) maxScale = fracStr.length;
    parsed.push({ sign, intStr, fracStr });
  }

  let totalScaled = 0n;
  for (const item of parsed) {
    const padded = item.fracStr.padEnd(maxScale, "0");
    totalScaled += item.sign * BigInt(item.intStr + padded);
  }

  const neg = totalScaled < 0n;
  const absStr = (neg ? -totalScaled : totalScaled).toString().padStart(maxScale + 1, "0");
  if (maxScale === 0) return `${neg ? "-" : ""}${absStr}`;
  const intPart = absStr.slice(0, -maxScale);
  const fracPart = absStr.slice(-maxScale);
  return `${neg ? "-" : ""}${intPart}.${fracPart}`;
}
