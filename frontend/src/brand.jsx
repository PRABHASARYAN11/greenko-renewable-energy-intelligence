import React from 'react';

// Original emblem for this prototype: a three-blade runner made of leaves
// above two water lines. It is not based on the Greenko logo.
export function BrandMark({ size = 40, className = '' }) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 56 56"
      role="img"
      aria-label="Renewable energy emblem"
    >
      <rect x="2" y="2" width="52" height="52" rx="14" fill="#0E4A37" />
      <rect
        x="2.6"
        y="2.6"
        width="50.8"
        height="50.8"
        rx="13.4"
        fill="none"
        stroke="#7FC8A4"
        strokeOpacity="0.5"
        strokeWidth="1.2"
      />
      <g transform="translate(28 24.5)">
        <g transform="rotate(0)">
          <path d="M0 -3.2 C 3.6 -8.4, 8.8 -12.6, 15.4 -14.2 C 14 -7.6, 9.8 -2.2, 3.4 0.6 Z" fill="#A6DEBF" />
        </g>
        <g transform="rotate(120)">
          <path d="M0 -3.2 C 3.6 -8.4, 8.8 -12.6, 15.4 -14.2 C 14 -7.6, 9.8 -2.2, 3.4 0.6 Z" fill="#D3EEDF" />
        </g>
        <g transform="rotate(240)">
          <path d="M0 -3.2 C 3.6 -8.4, 8.8 -12.6, 15.4 -14.2 C 14 -7.6, 9.8 -2.2, 3.4 0.6 Z" fill="#5FB58B" />
        </g>
        <circle r="3.4" fill="#F4FAF6" />
        <circle r="1.5" fill="#0E4A37" />
      </g>
      <path
        d="M14 43.2c4.6-2.7 9.3-2.7 14 0s9.4 2.7 14 0"
        fill="none"
        stroke="#8FD3AE"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path
        d="M19 47.4c3.2-1.8 6.4-1.8 9.6 0s6.4 1.8 9.6 0"
        fill="none"
        stroke="#5FB58B"
        strokeWidth="1.8"
        strokeLinecap="round"
        opacity="0.85"
      />
    </svg>
  );
}
