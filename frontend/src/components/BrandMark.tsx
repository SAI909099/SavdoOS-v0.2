export function BrandMark({ className = "h-9 w-9" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 40 40"
      className={className}
      role="img"
      aria-label="SavdoOS"
    >
      <defs>
        <linearGradient id="savdo-mark-gradient" x1="4" y1="2" x2="36" y2="38">
          <stop offset="0" stopColor="#0f172a" />
          <stop offset="1" stopColor="#065f46" />
        </linearGradient>
      </defs>
      <rect width="40" height="40" rx="12" fill="url(#savdo-mark-gradient)" />
      <path
        d="M27.2 13.2c-1.7-2.2-4.6-3.3-7.6-2.7-2.9.6-5 2.6-5 4.9 0 3.1 3.3 4.1 6.7 4.9 3.4.7 5.5 1.7 5.5 3.9 0 2.3-2.4 3.8-5.4 3.8-2.8 0-5.3-1.1-6.9-3.2"
        fill="none"
        stroke="#ffffff"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="31.5" cy="8.5" r="2" fill="#34d399" />
    </svg>
  );
}
