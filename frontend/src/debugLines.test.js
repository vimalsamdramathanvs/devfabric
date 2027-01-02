import {
  hasReportedLine,
  resolveValidLineNumber,
  splitSourceLines,
} from './debugLines';

describe('splitSourceLines', () => {
  test('splits LF, CRLF, CR, and Unicode U+2028/U+2029 line endings', () => {
    expect(splitSourceLines('a\nb\nc')).toEqual(['a', 'b', 'c']);
    expect(splitSourceLines('a\r\nb\r\nc')).toEqual(['a', 'b', 'c']);
    expect(splitSourceLines('a\rb\rc')).toEqual(['a', 'b', 'c']);
    expect(splitSourceLines('a\u2028b\u2029c')).toEqual(['a', 'b', 'c']);
  });

  test('returns empty array for empty or non-string input', () => {
    expect(splitSourceLines('')).toEqual([]);
    expect(splitSourceLines(null)).toEqual([]);
    expect(splitSourceLines(undefined)).toEqual([]);
  });
});

describe('resolveValidLineNumber', () => {
  test('returns 1-based integer within [1, totalLines]', () => {
    expect(resolveValidLineNumber(1, 5)).toBe(1);
    expect(resolveValidLineNumber(5, 5)).toBe(5);
    expect(resolveValidLineNumber('3', 5)).toBe(3);
  });

  test('returns null for missing, non-integer, or out-of-range values', () => {
    expect(resolveValidLineNumber(null, 5)).toBeNull();
    expect(resolveValidLineNumber(undefined, 5)).toBeNull();
    expect(resolveValidLineNumber('', 5)).toBeNull();
    expect(resolveValidLineNumber(false, 5)).toBeNull();
    expect(resolveValidLineNumber(true, 5)).toBeNull();
    expect(resolveValidLineNumber(0, 5)).toBeNull();
    expect(resolveValidLineNumber(-2, 5)).toBeNull();
    expect(resolveValidLineNumber(6, 5)).toBeNull();
    expect(resolveValidLineNumber(2.5, 5)).toBeNull();
    expect(resolveValidLineNumber(NaN, 5)).toBeNull();
    expect(resolveValidLineNumber(1, 0)).toBeNull();
  });
});

describe('hasReportedLine', () => {
  test('preserves 0 and positive numbers while excluding null/undefined/empty', () => {
    expect(hasReportedLine(0)).toBe(true);
    expect(hasReportedLine(4)).toBe(true);
    expect(hasReportedLine(null)).toBe(false);
    expect(hasReportedLine(undefined)).toBe(false);
    expect(hasReportedLine('')).toBe(false);
  });
});
