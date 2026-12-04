const dateFormat = new Intl.DateTimeFormat("ja-JP", { dateStyle: "long", timeZone: "UTC" });

/** "2026-12-04" as "2026年12月4日". */
export function formatDate(isoDate: string): string {
  return dateFormat.format(new Date(`${isoDate}T00:00:00Z`));
}

/** Today in US Eastern time, the time zone APOD publishes in, as YYYY-MM-DD. */
export function apodToday(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date());
}
