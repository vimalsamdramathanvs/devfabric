function getCodeFence(content, language = '') {
  const matches = String(content || '').match(/`{3,}/g) || [];
  const maxBackticks = matches.reduce((max, seq) => Math.max(max, seq.length), 2);
  const fence = '`'.repeat(maxBackticks + 1);
  return `${fence}${language}\n${content || ''}\n${fence}`;
}

export function sanitizeFilenamePart(value, fallback = 'item') {
  const cleaned = String(value || '')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .replace(/-{2,}/g, '-');

  return cleaned || fallback;
}

export function buildReportFilename({ operation, language, date = new Date() }) {
  const safeOp = sanitizeFilenamePart(operation, 'analysis');
  const safeLang = sanitizeFilenamePart(language, 'code');
  const isoDate = date.toISOString().slice(0, 10);
  return `devfabric-${safeOp}-${safeLang}-${isoDate}.md`;
}

export function buildMarkdownReport({
  operation,
  operationLabel,
  language,
  providerLabel,
  context,
  code,
  response,
  date = new Date(),
}) {
  if (!response) return '';

  const effectiveOp = operation || 'analysis';
  const effectiveLabel = operationLabel || effectiveOp;
  const effectiveLang = response.language || language || 'text';
  const lines = [
    `# DevFabric Analysis Report`,
    '',
    `- **Operation:** ${effectiveLabel} (\`${effectiveOp}\`)`,
    `- **Language:** ${effectiveLang}`,
  ];

  if (providerLabel) {
    lines.push(`- **Provider:** ${providerLabel}`);
  }

  lines.push(`- **Generated:** ${date.toISOString()}`);

  if (effectiveOp !== 'generate-tests' && context && context.trim()) {
    lines.push(`- **Context:** ${context.trim()}`);
  }

  lines.push('');

  if (effectiveOp === 'explain') {
    lines.push('## Explanation', '');
    lines.push(response.analysis ? response.analysis.trim() : '_No explanation returned._');
    lines.push('');

    if (Array.isArray(response.suggestions) && response.suggestions.length > 0) {
      lines.push('## Code Quality Suggestions', '');
      response.suggestions.forEach((suggestion) => {
        lines.push(`- ${suggestion}`);
      });
      lines.push('');
    }
  } else if (effectiveOp === 'generate-tests') {
    const tests = Array.isArray(response.tests) ? response.tests : [];
    const framework = response.framework || 'test';
    const count = typeof response.count === 'number' ? response.count : tests.length;

    lines.push('## Generated Tests', '');
    lines.push(
      `Generated **${count}** \`${framework}\` test block(s) for \`${effectiveLang}\`.`
    );
    lines.push('');

    if (tests.length === 0) {
      lines.push('_No test blocks were generated._', '');
    } else {
      tests.forEach((testCode, index) => {
        lines.push(`### Test Block ${index + 1}`, '');
        lines.push(getCodeFence(testCode, effectiveLang), '');
      });
    }
  } else if (effectiveOp === 'debug') {
    const details = Array.isArray(response.details) ? response.details : [];
    const issues = Array.isArray(response.issues) ? response.issues : [];
    const count = typeof response.count === 'number' ? response.count : details.length;

    lines.push('## Debugging Findings', '');

    if (count === 0 && details.length === 0 && issues.length === 0) {
      lines.push('No obvious static bugs or anti-patterns detected.', '');
    } else if (details.length > 0) {
      lines.push(`Found **${count}** issue(s).`, '');
      details.forEach((item, index) => {
        const severity = String(item.severity || 'info').toUpperCase();
        const linePart = item.line ? ` (Line ${item.line})` : '';
        lines.push(`### ${index + 1}. [${severity}]${linePart}`, '');
        lines.push(item.message || '');
        if (item.suggestion) {
          lines.push('', `**Fix:** ${item.suggestion}`);
        }
        lines.push('');
      });
    } else {
      lines.push(`Found **${count}** issue(s).`, '');
      issues.forEach((issue) => {
        lines.push(`- ${issue}`);
      });
      lines.push('');
    }
  }

  if (code && code.trim()) {
    lines.push('## Source Code', '');
    lines.push(getCodeFence(code, effectiveLang), '');
  }

  return `${lines.join('\n').trimEnd()}\n`;
}

export function downloadMarkdownFile(filename, markdownContent) {
  const blob = new Blob([markdownContent], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.style.display = 'none';

  document.body.appendChild(link);
  try {
    link.click();
  } finally {
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }
}
