import {
  buildMarkdownReport,
  buildReportFilename,
  sanitizeFilenamePart,
} from './reportExport';

describe('sanitizeFilenamePart', () => {
  test('escapes unsafe characters, path separators, and whitespace', () => {
    expect(sanitizeFilenamePart('../Python 3.12/foo\\bar?')).toBe('python-3-12-foo-bar');
    expect(sanitizeFilenamePart('generate-tests')).toBe('generate-tests');
    expect(sanitizeFilenamePart('   ///   ', 'fallback')).toBe('fallback');
  });
});

describe('buildReportFilename', () => {
  test('includes escaped operation, language, date, and .md extension', () => {
    const fixedDate = new Date('2027-01-01T10:00:00.000Z');
    expect(
      buildReportFilename({
        operation: 'generate-tests',
        language: 'TypeScript / JSX',
        date: fixedDate,
      })
    ).toBe('devfabric-generate-tests-typescript-jsx-2027-01-01.md');
  });
});

describe('buildMarkdownReport', () => {
  const fixedDate = new Date('2027-01-01T10:00:00.000Z');

  test('formats explanation reports with suggestions and context', () => {
    const md = buildMarkdownReport({
      operation: 'explain',
      operationLabel: 'Explain Code',
      language: 'python',
      providerLabel: 'Local Static Analyzer',
      context: 'FastAPI route',
      code: 'def add(a, b):\n    return a + b',
      response: {
        analysis: 'Adds two values together.',
        suggestions: ['Add type hints.', 'Add a docstring.'],
      },
      date: fixedDate,
    });

    expect(md).toContain('# DevFabric Analysis Report');
    expect(md).toContain('- **Operation:** Explain Code (`explain`)');
    expect(md).toContain('- **Language:** python');
    expect(md).toContain('- **Context:** FastAPI route');
    expect(md).toContain('## Explanation');
    expect(md).toContain('Adds two values together.');
    expect(md).toContain('## Code Quality Suggestions');
    expect(md).toContain('- Add type hints.');
    expect(md).toContain('```python\ndef add(a, b):\n    return a + b\n```');
  });

  test('formats debug findings with severity, line, and fix', () => {
    const md = buildMarkdownReport({
      operation: 'debug',
      operationLabel: 'Find Bugs',
      language: 'python',
      providerLabel: 'Local Static Analyzer',
      code: 'eval(x)',
      response: {
        count: 1,
        details: [
          {
            severity: 'error',
            line: 1,
            message: 'Avoid using eval().',
            suggestion: 'Use ast.literal_eval() instead.',
          },
        ],
      },
      date: fixedDate,
    });

    expect(md).toContain('## Debugging Findings');
    expect(md).toContain('Found **1** issue(s).');
    expect(md).toContain('### 1. [ERROR] (Line 1)');
    expect(md).toContain('Avoid using eval().');
    expect(md).toContain('**Fix:** Use ast.literal_eval() instead.');
  });

  test('formats generated tests and safely fences embedded backticks', () => {
    const md = buildMarkdownReport({
      operation: 'generate-tests',
      operationLabel: 'Generate Tests',
      language: 'javascript',
      providerLabel: 'Local Static Analyzer',
      code: 'const fn = () => 1;',
      response: {
        count: 1,
        framework: 'jest',
        language: 'javascript',
        tests: ['test("works", () => {\n  const s = "```";\n  expect(fn()).toBe(1);\n});'],
      },
      date: fixedDate,
    });

    expect(md).toContain('## Generated Tests');
    expect(md).toContain('Generated **1** `jest` test block(s) for `javascript`.');
    expect(md).toContain('````javascript');
    expect(md).toContain('expect(fn()).toBe(1);');
  });
});
