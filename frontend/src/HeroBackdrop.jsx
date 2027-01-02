import React from 'react';
import './HeroBackdrop.css';

// Decorative layers stay outside the hero's accessible content.
export default function HeroBackdrop() {
  return <div className="hero-backdrop" aria-hidden="true" />;
}
