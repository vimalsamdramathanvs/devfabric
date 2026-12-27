/**
 * TypeScript interfaces matching the FastAPI Pydantic models in app.py.
 */

export type SupportedLanguage = 'python' | 'javascript' | 'typescript';

export type OperationId = 'explain' | 'generate-tests' | 'debug';

export interface ResponseMetadata {
  provider?: string;
  model?: string;
  [key: string]: unknown;
}

/** Matches `CodeQuery` in app.py. */
export interface CodeQuery {
  code: string;
  query?: string;
  context?: string;
  language?: SupportedLanguage | string;
}

/** Matches `AIResponse` in app.py. */
export interface AIResponse {
  analysis: string;
  execution: string;
  suggestions: string[];
  metadata: ResponseMetadata;
}

/** Matches `TestGeneration` in app.py. */
export interface TestGeneration {
  language?: SupportedLanguage | string;
  code: string;
  framework?: string;
}

/** Matches `TestGenerationResponse` in app.py. */
export interface TestGenerationResponse {
  tests: string[];
  count: number;
  language: string;
  framework: string;
  metadata: ResponseMetadata;
}

/** Matches `DebugIssue` in app.py. */
export interface DebugIssue {
  severity: 'info' | 'warning' | 'error' | string;
  message: string;
  line?: number | null;
  suggestion: string;
}

/** Matches `DebugResponse` in app.py. */
export interface DebugResponse {
  issues: string[];
  details: DebugIssue[];
  count: number;
  metadata: ResponseMetadata;
}

export interface ValidationErrorDetail {
  msg: string;
  [key: string]: unknown;
}

export interface ApiErrorResponse {
  detail?: string | ValidationErrorDetail[];
}

export type AnalysisResult =
  | { type: 'explain'; data: AIResponse }
  | { type: 'generate-tests'; data: TestGenerationResponse }
  | { type: 'debug'; data: DebugResponse };
