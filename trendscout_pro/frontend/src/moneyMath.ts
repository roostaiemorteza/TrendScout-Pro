// Calculate a displayed difference in whole kuruş, without binary floating point.
function cents(value: string): bigint | null {
  const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(value);
  if (!match) return null;
  const amount = BigInt(match[2]) * 100n + BigInt((match[3] || '').padEnd(2, '0'));
  return match[1] ? -amount : amount;
}
export function moneyDifference(after: string | null, before: string | null): string | null {
  if (after == null || before == null) return null;
  const a = cents(after), b = cents(before);
  if (a === null || b === null) return null;
  const result = a - b, absolute = result < 0n ? -result : result;
  return `${result < 0n ? '-' : ''}${absolute / 100n}.${String(absolute % 100n).padStart(2, '0')}`;
}

// Only the small bounded display percentages are converted to Number.
export function moneyProportions(before: string | null, after: string | null): {before: number; after: number} | null {
  if (before == null || after == null) return null;
  const a = cents(before), b = cents(after);
  if (a === null || b === null || a < 0n || b < 0n) return null;
  const max = a > b ? a : b;
  if (max === 0n) return {before: 0, after: 0};
  return {before: Number(a * 10000n / max) / 100, after: Number(b * 10000n / max) / 100};
}
