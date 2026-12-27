import React, { useState } from 'react';
import './App.css';
import {
  AIResponse,
  AnalysisResult,
  ApiErrorResponse,
  CodeQuery,
  DebugResponse,
  OperationId,
  SupportedLanguage,
  TestGeneration,
  TestGenerationResponse,
} from './types';

interface OperationOption {
  id: OperationId;
  label: string;
  description: string;
  endpoint: string;
}

const SAMPLE_SNIPPETS: Record<SupportedLanguage, string> = {
  python: `def fetch_user_scores(users=[]):
    """Calculate average score for each user."""
    results = {}
    for user in users:
        try:
            score = eval(user["score_expr"])
            if score == None:
                continue
            print("Processing", user["name"])
            results[user["name"]] = score
        except:
            pass
    return results`,
  javascript: `function filterActiveUsers(users) {
  if (users == null) {
    console.log("No users provided");
    return [];
  }
  return users.filter((u) => u.active == true);
}`,
  typescript: `interface Task {
  id: number;
  title: string;
  done: boolean;
}

export function getPendingTasks(tasks: Task[]): Task[] {
  console.log("Filtering pending tasks:", tasks.length);
  return tasks.filter((task) => !task.done);
}`,
};

const OPERATIONS: OperationOption[] = [
  {
    id: 'explain',
    label: 'Explain Code',
    description: 'Break down structure, logic, and quality suggestions',
    endpoint: '/api/ai/explain',
  },
  {
    id: 'generate-tests',
    label: 'Generate Tests',
    description: 'Create unit test stubs and edge-case templates',
    endpoint: '/api/ai/generate-tests',
  },
  {
    id: 'debug',
    label: 'Find Bugs',
    description: 'Detect syntax errors, pitfalls, and anti-patterns',
    endpoint: '/api/ai/debug',
  },
];

function extractErrorMessage(data: ApiErrorResponse, status: number): string {
  if (typeof data.detail === 'string') {
    return data.detail;
  }
  if (Array.isArray(data.detail)) {
    return data.detail.map((d) => d.msg).join('; ');
  }
  return `Request failed with status ${status}`;
}

function App() {
  const [code, setCode] = useState<string>(SAMPLE_SNIPPETS.python);
  const [language, setLanguage] = useState<SupportedLanguage>('python');
  const [operation, setOperation] = useState<OperationId>('explain');
  const [context, setContext] = useState<string>('');
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [error, setError] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);
  const [copied, setCopied] = useState<boolean>(false);

  const selectedOp = OPERATIONS.find((op) => op.id === operation) || OPERATIONS[0];

  const handleLanguageChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const nextLang = e.target.value as SupportedLanguage;
    setLanguage(nextLang);
    setResult(null);
    setError('');
  };

  const handleLoadSample = () => {
    setCode(SAMPLE_SNIPPETS[language] || SAMPLE_SNIPPETS.python);
    setError('');
  };

  const handleAnalyze = async () => {
    if (!code.trim()) {
      setError('Please paste or load a code snippet before running DevFabric.');
      return;
    }

    setLoading(true);
    setError('');
    setResult(null);
    setCopied(false);

    const payload: CodeQuery | TestGeneration =
      operation === 'generate-tests'
        ? {
            code,
            language,
            framework: language === 'python' ? 'pytest' : 'jest',
          }
        : {
            code,
            query: operation,
            context,
            language,
          };

    try {
      const res = await fetch(selectedOp.endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const rawData: unknown = await res.json().catch(() => ({}));

      if (!res.ok) {
        const errData =
          rawData && typeof rawData === 'object' ? (rawData as ApiErrorResponse) : {};
        throw new Error(extractErrorMessage(errData, res.status));
      }

      if (operation === 'explain') {
        setResult({ type: 'explain', data: rawData as AIResponse });
      } else if (operation === 'generate-tests') {
        setResult({ type: 'generate-tests', data: rawData as TestGenerationResponse });
      } else {
        setResult({ type: 'debug', data: rawData as DebugResponse });
      }
    } catch (err) {
      const message =
        err instanceof Error && err.message
          ? err.message
          : 'Unable to reach the DevFabric API. Make sure the backend server is running.';
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const getCopyText = (): string => {
    if (!result) return '';
    if (result.type === 'explain') {
      return result.data.analysis || '';
    }
    if (result.type === 'generate-tests') {
      return (result.data.tests || []).join('\n\n');
    }
    return (result.data.issues || []).join('\n');
  };

  const handleCopy = async () => {
    const text = getCopyText();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError('Could not copy output to clipboard in this browser context.');
    }
  };

  const providerLabel =
    result?.data.metadata?.provider === 'openai-compatible'
      ? `LLM: ${result.data.metadata.model || 'OpenAI-compatible'}`
      : 'Local Static Analyzer';

  return (
    <div className="app">
      <header className="hero" id="top">
        <h1>DevFabric</h1>
        <p className="subtitle">
          Open-source AI-powered Developer Experience Platform for code understanding,
          debugging, automated test generation, and code quality checks.
        </p>
      </header>

      <main className="container">
        <section className="card" id="operations">
          <div className="card-header">
            <h2>1. Choose Operation</h2>
          </div>
          <div className="op-grid" role="radiogroup" aria-label="Analysis operation">
            {OPERATIONS.map((op) => (
              <button
                key={op.id}
                type="button"
                className={`op-card ${operation === op.id ? 'active' : ''}`}
                onClick={() => setOperation(op.id)}
                aria-pressed={operation === op.id}
              >
                <span className="op-title">{op.label}</span>
                <span className="op-desc">{op.description}</span>
              </button>
            ))}
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <h2>2. Source Code</h2>
            <div className="controls">
              <select
                aria-label="Programming language"
                value={language}
                onChange={handleLanguageChange}
              >
                <option value="python">Python</option>
                <option value="javascript">JavaScript</option>
                <option value="typescript">TypeScript</option>
              </select>
              <button type="button" className="btn-secondary" onClick={handleLoadSample}>
                Load Sample
              </button>
            </div>
          </div>

          <textarea
            aria-label="Code to analyze"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="Paste your source code here..."
            rows={12}
            spellCheck={false}
          />

          {operation !== 'generate-tests' && (
            <div className="context-row">
              <label htmlFor="context-input">Optional context</label>
              <input
                id="context-input"
                type="text"
                value={context}
                onChange={(e) => setContext(e.target.value)}
                placeholder="e.g., FastAPI route handler, homework helper, performance review..."
              />
            </div>
          )}

          <div className="action-row">
            <button
              type="button"
              className="btn-primary"
              onClick={handleAnalyze}
              disabled={loading}
            >
              {loading ? 'Analyzing...' : `Run ${selectedOp.label}`}
            </button>
          </div>
        </section>

        {error && (
          <div className="alert-error" role="alert">
            <strong>Error:</strong> {error}
          </div>
        )}

        {result && (
          <section className="card response" aria-live="polite">
            <div className="card-header">
              <div className="response-title">
                <h2>Result</h2>
                <span className="provider-badge">{providerLabel}</span>
              </div>
              <button type="button" className="btn-secondary" onClick={handleCopy}>
                {copied ? 'Copied!' : 'Copy Output'}
              </button>
            </div>

            {result.type === 'explain' && (
              <>
                <pre className="output-block">{result.data.analysis}</pre>
                {Array.isArray(result.data.suggestions) && result.data.suggestions.length > 0 && (
                  <div className="suggestions">
                    <h3>Code Quality Suggestions</h3>
                    <ul>
                      {result.data.suggestions.map((suggestion, index) => (
                        <li key={index}>{suggestion}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            )}

            {result.type === 'generate-tests' && (
              <>
                <p className="result-meta">
                  Generated <strong>{result.data.count}</strong> {result.data.framework} test
                  block(s) for {result.data.language}.
                </p>
                {(result.data.tests || []).map((testCode, index) => (
                  <pre className="output-block" key={index}>
                    {testCode}
                  </pre>
                ))}
              </>
            )}

            {result.type === 'debug' && (
              <>
                {result.data.count === 0 ? (
                  <div className="alert-success">
                    No obvious static bugs or anti-patterns detected.
                  </div>
                ) : (
                  <div className="issue-list">
                    {(result.data.details || []).map((item, index) => (
                      <div className={`issue-item severity-${item.severity}`} key={index}>
                        <div className="issue-meta">
                          <span className="severity-pill">{item.severity.toUpperCase()}</span>
                          {item.line && <span className="line-pill">Line {item.line}</span>}
                        </div>
                        <p className="issue-message">{item.message}</p>
                        {item.suggestion && (
                          <p className="issue-suggestion">Fix: {item.suggestion}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </section>
        )}
      </main>

      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <a className="footer-logo" href="#top">
              DevFabric
            </a>
            <p>
              Open-source tools for understanding code, finding bugs, and generating tests.
            </p>
          </div>

          <nav className="footer-grid" aria-label="Footer">
            <div className="footer-column">
              <h2>Tools</h2>
              <ul>
                {OPERATIONS.map((op) => (
                  <li key={op.id}>
                    <a
                      href="#operations"
                      onClick={() => setOperation(op.id)}
                    >
                      {op.label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>

            <div className="footer-column">
              <h2>Community</h2>
              <ul>
                <li>
                  <a
                    href="https://github.com/deepikagandla7456/devfabric"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    GitHub repository
                  </a>
                </li>
                <li>
                  <a
                    href="https://github.com/deepikagandla7456/devfabric/blob/main/.github/CONTRIBUTING.md"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Contributing
                  </a>
                </li>
                <li>
                  <a
                    href="https://github.com/deepikagandla7456/devfabric/issues"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Report an issue
                  </a>
                </li>
              </ul>
            </div>

            <div className="footer-column">
              <h2>Resources</h2>
              <ul>
                <li>
                  <a href="/docs" target="_blank" rel="noopener noreferrer">
                    API documentation
                  </a>
                </li>
                <li>
                  <a href="/api/health" target="_blank" rel="noopener noreferrer">
                    API health
                  </a>
                </li>
              </ul>
            </div>
          </nav>

          <div className="footer-bottom">
            <p>&copy; {new Date().getFullYear()} DevFabric &mdash; Open source.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}

export default App;
