/** Original geometric bus-wheel SVG emblem (not a State Emblem or real agency logo). */
export function BusWheelLogo({ className = 'w-9 h-9' }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 40 40"
      className={className}
      role="img"
      aria-label="Geometric bus wheel logo"
      fill="none"
    >
      <circle cx="20" cy="20" r="18" className="fill-primary" />
      <circle cx="20" cy="20" r="12" stroke="#EEF0FA" strokeWidth="2.5" />
      <circle cx="20" cy="20" r="4" className="fill-primary-tint" />
      <line x1="20" y1="8" x2="20" y2="16" stroke="#EEF0FA" strokeWidth="2.2" strokeLinecap="round" />
      <line x1="20" y1="24" x2="20" y2="32" stroke="#EEF0FA" strokeWidth="2.2" strokeLinecap="round" />
      <line x1="8" y1="20" x2="16" y2="20" stroke="#EEF0FA" strokeWidth="2.2" strokeLinecap="round" />
      <line x1="24" y1="20" x2="32" y2="20" stroke="#EEF0FA" strokeWidth="2.2" strokeLinecap="round" />
      <rect x="13" y="13" width="14" height="14" rx="2" stroke="#EEF0FA" strokeWidth="1" opacity="0.45" transform="rotate(45 20 20)" />
    </svg>
  );
}
