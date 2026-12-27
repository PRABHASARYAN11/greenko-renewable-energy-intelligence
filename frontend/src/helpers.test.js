import { describe, expect, test } from 'vitest';
import { formatAge, formatShapValue, formatTime, isStale } from './helpers';

describe('helpers', () => {
  test('treats aware UTC timestamps as the same instant', () => {
    expect(formatTime('2026-12-27T15:50:20+00:00')).toBe(formatTime('2026-12-27T15:50:20Z'));
    expect(formatTime('2026-12-27T15:50:20+00:00')).not.toBe('—');
  });

  test('marks old predictions as stale and recent ones as fresh', () => {
    const now = Date.parse('2026-12-27T16:00:00Z');
    expect(isStale('2026-12-27T15:50:00Z', now)).toBe(false);
    expect(isStale('2026-12-27T15:00:00Z', now)).toBe(true);
    expect(formatAge('2026-12-27T15:00:00Z', now)).toBe('1 h');
  });

  test('formats SHAP values with a sign and missing data as a dash', () => {
    expect(formatShapValue(1.23456)).toBe('+1.2346');
    expect(formatShapValue(-0.5)).toBe('-0.5000');
    expect(formatTime(null)).toBe('—');
  });
});
