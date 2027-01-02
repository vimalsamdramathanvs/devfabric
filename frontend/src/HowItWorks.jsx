import React from 'react';
import './HowItWorks.css';

const STEPS = [
  {
    title: 'Enter your code',
    description: 'Choose Python, JavaScript or TypeScript, then paste your code or load a sample.',
    icon: (
      <>
        <rect x="3" y="4" width="18" height="16" rx="3" />
        <path d="M3 8h18m-12 3-3 3 3 3m6-6 3 3-3 3" />
      </>
    ),
  },
  {
    title: 'Choose a tool',
    description: 'Select Explain Code, Find Bugs or Generate Tests, then run the operation.',
    icon: (
      <>
        <path d="M4 6h10m-10 6h6m-6 6h10" />
        <circle cx="17" cy="6" r="3" />
        <path d="m15 12 6 4-6 4z" />
      </>
    ),
  },
  {
    title: 'Review the result',
    description: 'Read the analysis or generated tests, copy useful output and verify it in your project.',
    icon: (
      <>
        <path d="M6 3h9l4 4v14H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm9 0v5h4" />
        <path d="m8 14 2.5 2.5L16 11" />
      </>
    ),
  },
];

export default function HowItWorks() {
  return (
    <section className="how-it-works card" aria-labelledby="how-it-works-title">
      <h2 id="how-it-works-title">How It Works</h2>
      <ol className="how-steps">
        {STEPS.map((step, index) => (
          <li className="how-step" key={step.title}>
            <div className="how-illustration" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                {step.icon}
              </svg>
              <span className="how-number">{index + 1}</span>
            </div>
            <div className="how-copy">
              <h3>{step.title}</h3>
              <p>{step.description}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
