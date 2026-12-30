import { describe, expect, it } from 'vitest';
import { percentToRate, rateToPercent } from './rates';

describe('exact rate input conversion', () => {
  it('converts percentages without floating point arithmetic', () => {
    expect(percentToRate('30')).toBe('0.30');
    expect(percentToRate('7,5')).toBe('0.075');
    expect(percentToRate('0')).toBe('0.00');
    expect(percentToRate('')).toBe('');
  });
  it('preserves the numerical value and digits on a round trip', () => {
    for (const value of ['0.30', '0.075', '0.000001', '0.00']) {
      expect(percentToRate(rateToPercent(value))).toBe(value);
    }
  });
});
