const dateFormat = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const dateTimeFormat = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  timeZone: "UTC", hourCycle: "h23",
});
const metricFormat = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const integerFormat = new Intl.NumberFormat("en-GB");
const signedFormat = new Intl.NumberFormat("en-GB", { signDisplay: "exceptZero", minimumFractionDigits: 1, maximumFractionDigits: 1 });

export const dateUtc = (value: string) => dateFormat.format(new Date(value));
export const timeUtc = (value: string) => dateTimeFormat.format(new Date(value));
export const metric = (value: number) => metricFormat.format(value);
export const number = (value: number) => integerFormat.format(value);
export const signedMetric = (value: number) => signedFormat.format(value);
