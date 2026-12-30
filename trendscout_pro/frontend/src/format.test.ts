import { describe, expect, it } from 'vitest';
import { money, percent } from './ui';

describe('financial display formatting', () => {
  it('formats Turkish currency and fractions using the Turkish locale', () => {
    expect(money('1234.56', 'tr')).toContain('1.234,56');
    expect(percent('0.30', 'tr')).toContain('30');
  });
  it('does not display missing or invalid values as zero', () => {
    expect(money(null, 'en')).toBe('—');
    expect(percent('not-a-number', 'en')).toBe('—');
  });
  it('does not lose precision when displaying a very large integer amount', () => {
    expect(money('1234567890123.45', 'en')).toContain('1234567890123.45');
  });
});
