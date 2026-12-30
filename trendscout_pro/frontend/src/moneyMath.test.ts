import { describe, expect, it } from 'vitest';
import { moneyDifference, moneyProportions } from './moneyMath';

describe('exact displayed price differences', () => {
  it('subtracts large and fractional amounts without floating point', () => {
    expect(moneyDifference('487.85', '360')).toBe('127.85');
    expect(moneyDifference('1.00', '1.01')).toBe('-0.01');
    expect(moneyDifference('1000000000000.01', '0.02')).toBe('999999999999.99');
  });
  it('does not invent differences for unavailable or malformed values', () => {
    expect(moneyDifference(null, '1')).toBeNull();
    expect(moneyDifference('1.234', '1')).toBeNull();
  });
  it('scales comparison bars from exact nonnegative amounts', () => {
    expect(moneyProportions('360', '487.85')).toEqual({before: 73.79, after: 100});
    expect(moneyProportions('0', '0')).toEqual({before: 0, after: 0});
    expect(moneyProportions('-1', '5')).toBeNull();
    expect(moneyProportions(null, '5')).toBeNull();
  });
});
