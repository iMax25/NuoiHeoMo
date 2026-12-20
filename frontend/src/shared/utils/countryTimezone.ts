/**
 * Country & major port/city timezone mapping for international export buyers.
 * Uses native Intl.DateTimeFormat so DST transitions are handled accurately without external libs.
 */

const CITY_TIMEZONE_OVERRIDES: Array<{ pattern: RegExp; tz: string; cityLabel?: string }> = [
  // USA
  { pattern: /new york|boston|miami|atlanta|charleston|savannah|philadelphia|newark|virginia|norfolk/i, tz: "America/New_York" },
  { pattern: /chicago|houston|dallas|new orleans|minneapolis|austin|texas/i, tz: "America/Chicago" },
  { pattern: /denver|phoenix|salt lake|colorado/i, tz: "America/Denver" },
  { pattern: /los angeles|long beach|san francisco|oakland|seattle|tacoma|portland|california|san diego/i, tz: "America/Los_Angeles" },
  // Canada
  { pattern: /vancouver|victoria|british columbia/i, tz: "America/Vancouver" },
  { pattern: /toronto|montreal|ottawa|halifax|quebec|ontario/i, tz: "America/Toronto" },
  { pattern: /calgary|edmonton|alberta/i, tz: "America/Edmonton" },
  // Australia
  { pattern: /perth|fremantle|western australia/i, tz: "Australia/Perth" },
  { pattern: /brisbane|queensland/i, tz: "Australia/Brisbane" },
  { pattern: /adelaide/i, tz: "Australia/Adelaide" },
  { pattern: /sydney|melbourne|botany|victoria/i, tz: "Australia/Sydney" },
  // Russia
  { pattern: /vladivostok|nakhodka/i, tz: "Asia/Vladivostok" },
  { pattern: /novosibirsk/i, tz: "Asia/Novosibirsk" },
  { pattern: /moscow|st\.? petersburg|saint petersburg|novorossiysk/i, tz: "Europe/Moscow" },
  // Brazil
  { pattern: /manaus/i, tz: "America/Manaus" },
  { pattern: /sao paulo|são paulo|santos|rio de janeiro|paranagua/i, tz: "America/Sao_Paulo" },
  // Mexico
  { pattern: /tijuana|ensenada/i, tz: "America/Tijuana" },
  { pattern: /mexico city|veracruz|manzanillo|monterrey|guadalajara/i, tz: "America/Mexico_City" },
];

const COUNTRY_DEFAULT_TIMEZONES: Record<string, string> = {
  VN: "Asia/Ho_Chi_Minh",
  US: "America/New_York",
  CA: "America/Toronto",
  MX: "America/Mexico_City",
  BR: "America/Sao_Paulo",
  AR: "America/Argentina/Buenos_Aires",
  CL: "America/Santiago",
  CO: "America/Bogota",
  PE: "America/Lima",
  GB: "Europe/London",
  UK: "Europe/London",
  IE: "Europe/Dublin",
  PT: "Europe/Lisbon",
  DE: "Europe/Berlin",
  FR: "Europe/Paris",
  NL: "Europe/Amsterdam",
  BE: "Europe/Brussels",
  ES: "Europe/Madrid",
  IT: "Europe/Rome",
  CH: "Europe/Zurich",
  AT: "Europe/Vienna",
  PL: "Europe/Warsaw",
  CZ: "Europe/Prague",
  DK: "Europe/Copenhagen",
  SE: "Europe/Stockholm",
  NO: "Europe/Oslo",
  FI: "Europe/Helsinki",
  GR: "Europe/Athens",
  RO: "Europe/Bucharest",
  HU: "Europe/Budapest",
  BG: "Europe/Sofia",
  UA: "Europe/Kyiv",
  RU: "Europe/Moscow",
  TR: "Europe/Istanbul",
  AE: "Asia/Dubai",
  SA: "Asia/Riyadh",
  QA: "Asia/Qatar",
  KW: "Asia/Kuwait",
  OM: "Asia/Muscat",
  BH: "Asia/Bahrain",
  IL: "Asia/Jerusalem",
  JO: "Asia/Amman",
  EG: "Africa/Cairo",
  ZA: "Africa/Johannesburg",
  MA: "Africa/Casablanca",
  NG: "Africa/Lagos",
  KE: "Africa/Nairobi",
  IN: "Asia/Kolkata",
  PK: "Asia/Karachi",
  BD: "Asia/Dhaka",
  LK: "Asia/Colombo",
  TH: "Asia/Bangkok",
  ID: "Asia/Jakarta",
  MY: "Asia/Kuala_Lumpur",
  SG: "Asia/Singapore",
  PH: "Asia/Manila",
  KH: "Asia/Phnom_Penh",
  LA: "Asia/Vientiane",
  MM: "Asia/Yangon",
  CN: "Asia/Shanghai",
  HK: "Asia/Hong_Kong",
  TW: "Asia/Taipei",
  JP: "Asia/Tokyo",
  KR: "Asia/Seoul",
  AU: "Australia/Sydney",
  NZ: "Pacific/Auckland",
};

export interface BuyerLocalTimeInfo {
  timeZone: string;
  formattedTime: string;
  shortZone: string;
  weekday: string;
  hour24: number;
  businessStatus: "business" | "off_hours" | "night";
  businessStatusLabel: string;
  locationLabel: string;
}

export function resolveBuyerTimezone(
  countryCode?: string | null,
  cityOrPort?: string | null
): string | null {
  if (cityOrPort) {
    for (const rule of CITY_TIMEZONE_OVERRIDES) {
      if (rule.pattern.test(cityOrPort)) {
        return rule.tz;
      }
    }
  }
  if (!countryCode) return null;
  const code = countryCode.trim().toUpperCase();
  return COUNTRY_DEFAULT_TIMEZONES[code] ?? null;
}

export function getBuyerLocalTime(
  countryCode?: string | null,
  cityOrPort?: string | null,
  countryName?: string | null,
  now: Date = new Date()
): BuyerLocalTimeInfo | null {
  const timeZone = resolveBuyerTimezone(countryCode, cityOrPort);
  if (!timeZone) return null;

  try {
    const timeFmt = new Intl.DateTimeFormat("vi-VN", {
      timeZone,
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
    const hourFmt = new Intl.DateTimeFormat("en-US", {
      timeZone,
      hour: "numeric",
      hour12: false,
    });
    const weekdayFmt = new Intl.DateTimeFormat("vi-VN", {
      timeZone,
      weekday: "short",
    });
    const zoneParts = new Intl.DateTimeFormat("en-US", {
      timeZone,
      timeZoneName: "short",
    }).formatToParts(now);

    const shortZone =
      zoneParts.find((p) => p.type === "timeZoneName")?.value ?? timeZone.split("/")[1] ?? "";
    const parsedHour = Number.parseInt(hourFmt.format(now), 10);
    const hour24 = Number.isFinite(parsedHour) ? parsedHour % 24 : 12;

    let businessStatus: BuyerLocalTimeInfo["businessStatus"] = "off_hours";
    let businessStatusLabel = "Ngoài giờ HC";
    if (hour24 >= 8 && hour24 < 18) {
      businessStatus = "business";
      businessStatusLabel = "Giờ làm việc";
    } else if (hour24 >= 22 || hour24 < 6) {
      businessStatus = "night";
      businessStatusLabel = "Đêm khuya";
    }

    const locationLabel =
      cityOrPort?.trim() || countryName?.trim() || countryCode?.toUpperCase() || timeZone;

    return {
      timeZone,
      formattedTime: timeFmt.format(now),
      shortZone,
      weekday: weekdayFmt.format(now),
      hour24,
      businessStatus,
      businessStatusLabel,
      locationLabel,
    };
  } catch {
    return null;
  }
}

/**
 * Convert ISO-3166 alpha-2 code to Unicode regional indicator flag (e.g. "DE" -> "🇩🇪").
 */
export function countryCodeToFlag(countryCode?: string | null): string {
  if (!countryCode) return "";
  const code = countryCode.trim().toUpperCase();
  if (!/^[A-Z]{2}$/.test(code)) return "";
  const mapped = code === "UK" ? "GB" : code;
  const base = 0x1f1e6;
  return String.fromCodePoint(
    base + mapped.charCodeAt(0) - 65,
    base + mapped.charCodeAt(1) - 65
  );
}
