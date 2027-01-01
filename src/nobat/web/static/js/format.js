const numberFormatter = new Intl.NumberFormat("fa-IR");
const priceFormatter = new Intl.NumberFormat("fa-IR", {
  maximumFractionDigits: 0,
});

export const STATUS_LABELS = {
  booked: "رزرو شده",
  completed: "انجام شده",
  cancelled: "لغو شده",
  no_show: "عدم حضور",
};

export const WEEKDAYS = [
  { value: 5, label: "شنبه" },
  { value: 6, label: "یکشنبه" },
  { value: 0, label: "دوشنبه" },
  { value: 1, label: "سه‌شنبه" },
  { value: 2, label: "چهارشنبه" },
  { value: 3, label: "پنجشنبه" },
  { value: 4, label: "جمعه" },
];

export function formatNumber(value) {
  return numberFormatter.format(value);
}

export function formatPrice(price) {
  if (price === null || price === undefined) return "بدون هزینه مشخص";
  if (Number(price) === 0) return "رایگان";
  return `${priceFormatter.format(price)} تومان`;
}

export function formatDuration(minutes) {
  return `${formatNumber(minutes)} دقیقه`;
}

function datePartsInTimezone(date, timeZone) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  return Object.fromEntries(parts.map((part) => [part.type, part.value]));
}

export function todayInTimezone(timeZone = "Asia/Tehran") {
  try {
    const { year, month, day } = datePartsInTimezone(new Date(), timeZone);
    return `${year}-${month}-${day}`;
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

export function addDays(isoDate, amount) {
  const date = new Date(`${isoDate}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + amount);
  return date.toISOString().slice(0, 10);
}

export function upcomingDates(timeZone, count = 14) {
  const start = todayInTimezone(timeZone);
  return Array.from({ length: count }, (_, index) => addDays(start, index));
}

function noonUtc(isoDate) {
  return new Date(`${isoDate}T12:00:00Z`);
}

export function formatJalaliDate(isoDate, options = {}) {
  return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
    timeZone: "UTC",
    weekday: options.weekday ? "long" : undefined,
    day: "numeric",
    month: "long",
    year: options.year ? "numeric" : undefined,
  }).format(noonUtc(isoDate));
}

export function formatWeekday(isoDate) {
  return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
    timeZone: "UTC",
    weekday: "long",
  }).format(noonUtc(isoDate));
}

export function formatJalaliDay(isoDate) {
  return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
  }).format(noonUtc(isoDate));
}

export function formatJalaliYear(isoDate) {
  return new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
    timeZone: "UTC",
    year: "numeric",
  }).format(noonUtc(isoDate));
}

export function relativeDayLabel(isoDate, timeZone) {
  const today = todayInTimezone(timeZone);
  if (isoDate === today) return "امروز";
  if (isoDate === addDays(today, 1)) return "فردا";
  return formatWeekday(isoDate);
}

export function formatTime(isoDateTime, timeZone = "Asia/Tehran") {
  try {
    return new Intl.DateTimeFormat("fa-IR", {
      timeZone,
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).format(new Date(isoDateTime));
  } catch {
    return new Intl.DateTimeFormat("fa-IR", {
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).format(new Date(isoDateTime));
  }
}

export function formatAppointmentDateTime(appointment) {
  const timeZone = appointment.provider_timezone || "Asia/Tehran";
  const startsAt = appointment.starts_at_local || appointment.starts_at;
  const date = new Intl.DateTimeFormat("fa-IR-u-ca-persian", {
    timeZone,
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(startsAt));
  return `${date}، ساعت ${formatTime(startsAt, timeZone)}`;
}

const DIGITS = {
  "۰": "0",
  "۱": "1",
  "۲": "2",
  "۳": "3",
  "۴": "4",
  "۵": "5",
  "۶": "6",
  "۷": "7",
  "۸": "8",
  "۹": "9",
  "٠": "0",
  "١": "1",
  "٢": "2",
  "٣": "3",
  "٤": "4",
  "٥": "5",
  "٦": "6",
  "٧": "7",
  "٨": "8",
  "٩": "9",
};

export function normalizePhone(value) {
  const latin = [...value.trim()]
    .map((character) => DIGITS[character] || character)
    .join("");
  const compact = latin.replace(/[\s()-]/g, "");
  if (/^09\d{9}$/.test(compact)) return `+98${compact.slice(1)}`;
  if (/^989\d{9}$/.test(compact)) return `+${compact}`;
  return compact;
}

export function isValidPhone(value) {
  return /^\+[1-9]\d{7,14}$/.test(value) || /^09\d{9}$/.test(value);
}

export function isValidEmail(value) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}
