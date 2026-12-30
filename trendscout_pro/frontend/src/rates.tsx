import { useEffect, useRef, useState } from 'react';

// Decimal-point shifts preserve the exact digits sent to the API.
function shift(value: string, places: number): string {
  const normalized = value.trim().replace(',', '.');
  if (!/^\d+(?:\.\d*)?$/.test(normalized)) return value;
  const [whole, fraction = ''] = normalized.split('.');
  const integer = whole.replace(/^0+(?=\d)/, '');
  const digits = integer + fraction;
  const point = integer.length + places;
  if (point <= 0) return `0.${'0'.repeat(-point)}${digits}`;
  if (point >= digits.length) return (digits + '0'.repeat(point - digits.length)).replace(/^0+(?=\d)/, '');
  return `${digits.slice(0, point).replace(/^0+(?=\d)/, '')}.${digits.slice(point)}`;
}
export const rateToPercent = (value: string) => value === '' ? '' : shift(value, 2);
export const percentToRate = (value: string) => value === '' ? '' : shift(value, -2);

export function RateInput({value, onChange, disabled}: {value: string; onChange: (value: string) => void; disabled?: boolean}) {
  const [text, setText] = useState(() => rateToPercent(value));
  const lastSent = useRef(value);
  useEffect(() => { if (value !== lastSent.current) { setText(rateToPercent(value)); lastSent.current = value; } }, [value]);
  return <input inputMode="decimal" value={text} disabled={disabled} onChange={event => { const next = event.target.value; setText(next); lastSent.current = percentToRate(next); onChange(lastSent.current); }}/>
}
