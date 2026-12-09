/** Formatting, IDR currency, and Lab SKJ operational calculation helpers. */

export function formatIdr(amount: number): string {
  return new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatBytes(bytes: number): string {
  if (bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const idx = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** idx;
  return `${value.toFixed(idx >= 2 ? 2 : 0)} ${units[idx]}`;
}

export function calculatePue(itWatts: number, nonItWatts: number): {
  pue: number;
  totalWatts: number;
  btuPerHour: number;
  withinTarget: boolean;
} {
  const safeIt = Math.max(itWatts, 1);
  const safeNonIt = Math.max(nonItWatts, 0);
  const totalWatts = safeIt + safeNonIt;
  const pue = Number((totalWatts / safeIt).toFixed(2));
  return {
    pue,
    totalWatts,
    btuPerHour: Number((safeIt * 3.412).toFixed(1)),
    withinTarget: pue <= 1.5,
  };
}

export function estimateAwsSavings(storageTb: number, egressMultiplier: number): {
  monggoIdr: number;
  awsTotalIdr: number;
  savingsPercent: number;
} {
  const rate = storageTb >= 10 ? 90_000 : 100_000;
  const monggoIdr = Math.round(storageTb * rate);
  const awsStorage = Math.round(storageTb * 0.025 * 1000 * 16_000);
  const awsEgress = Math.round(storageTb * egressMultiplier * 0.09 * 1000 * 16_000);
  const awsTotalIdr = awsStorage + awsEgress;
  const savingsPercent = awsTotalIdr > 0 ? Number((((awsTotalIdr - monggoIdr) / awsTotalIdr) * 100).toFixed(1)) : 0;
  return { monggoIdr, awsTotalIdr, savingsPercent };
}
