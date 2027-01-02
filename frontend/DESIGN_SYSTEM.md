# Frontend design scale

The application imports its shared tokens from `src/design-tokens.css` through
`src/App.css`. Use these custom properties for component spacing and type sizes.
Spacing values are in CSS pixels. Type values use rem units so they follow the
user's root font-size preference (pixel equivalents assume a 16px root).

## Spacing

| Token | Value |
| --- | --- |
| `--space-1` | 4px |
| `--space-2` | 8px |
| `--space-4` | 16px |
| `--space-6` | 24px |
| `--space-8` | 32px |
| `--space-12` | 48px |
| `--space-16` | 64px |

## Typography

| Token | Value | Default equivalent |
| --- | --- | --- |
| `--text-xs` | 0.75rem | 12px |
| `--text-sm` | 0.875rem | 14px |
| `--text-base` | 1rem | 16px |
| `--text-lg` | 1.125rem | 18px |
| `--text-xl` | 1.5rem | 24px |
| `--text-2xl` | 2rem | 32px |
| `--text-3xl` | 3rem | 48px |

## Usage

```css
.example-card {
  padding: var(--space-6);
  gap: var(--space-4);
  font-size: var(--text-base);
}

.example-card h2 {
  margin-bottom: var(--space-2);
  font-size: var(--text-xl);
}
```

Use the same tokens in media queries when changing layout or heading size.
Keep zero and auto values where needed for alignment. Border widths, radii,
content widths and breakpoints can use values suited to their own purpose.
