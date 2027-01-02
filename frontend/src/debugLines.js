/**
 * Split submitted source code into individual lines using LF, CRLF, CR,
 * and Unicode line/paragraph separator boundaries.
 *
 * @param {string} code
 * @returns {string[]}
 */
export function splitSourceLines(code) {
  if (typeof code !== 'string' || code.length === 0) {
    return [];
  }
  return code.split(/\r\n|\r|\n|\u2028|\u2029/);
}

/**
 * Validate a 1-based line number against the submitted source line count.
 * Returns null for missing, non-integer, or out-of-range values without
 * altering the analyzer's reported value.
 *
 * @param {unknown} rawLine
 * @param {number} totalLines
 * @returns {number | null}
 */
export function resolveValidLineNumber(rawLine, totalLines) {
  if (
    rawLine === null ||
    rawLine === undefined ||
    rawLine === '' ||
    typeof rawLine === 'boolean' ||
    !Number.isInteger(totalLines) ||
    totalLines < 1
  ) {
    return null;
  }

  const parsed = typeof rawLine === 'number' ? rawLine : Number(rawLine);
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > totalLines) {
    return null;
  }

  return parsed;
}

/**
 * Check whether an analyzer finding carries a displayable line value.
 *
 * @param {unknown} rawLine
 * @returns {boolean}
 */
export function hasReportedLine(rawLine) {
  return rawLine !== null && rawLine !== undefined && rawLine !== '';
}
