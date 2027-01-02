import React from 'react';
import darkMark from './assets/devfabric-mark-dark.svg';
import lightMark from './assets/devfabric-mark-light.svg';

// The adjacent wordmark supplies the accessible name.
export default function BrandMark() {
  return (
    <picture className="brand-mark">
      <source media="(prefers-color-scheme: light)" srcSet={lightMark} />
      <img src={darkMark} alt="" width="64" height="64" />
    </picture>
  );
}
