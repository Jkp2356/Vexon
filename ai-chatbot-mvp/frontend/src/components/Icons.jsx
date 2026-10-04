// Stroke icons shared across the UI (same set as the design reference).
const PATHS = {
  clip: "M20 11l-8 8a5 5 0 01-7-7l8-8a3.5 3.5 0 015 5l-8 8a2 2 0 01-3-3l7-7",
  mic: "M9 3h6v11H9zM5 11a7 7 0 0014 0M12 18v3",
  up: "M12 19V5M5 12l7-7 7 7",
  plus: "M12 5v14M5 12h14",
  doc: "M6 3h8l4 4v14H6zM14 3v4h4M9 13h6M9 17h6",
  deck: "M5 4h14a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2V6a2 2 0 012-2zM12 16v4M8 20h8",
  img: "M5 4h14a3 3 0 013 3v10a3 3 0 01-3 3H5a3 3 0 01-3-3V7a3 3 0 013-3zM4 18l5-5 4 4 3-3 4 4",
  code: "M8 8l-4 4 4 4M16 8l4 4-4 4",
  copy: "M10 8h8a2 2 0 012 2v8a2 2 0 01-2 2h-8a2 2 0 01-2-2v-8a2 2 0 012-2zM16 8V6a2 2 0 00-2-2H6a2 2 0 00-2 2v8a2 2 0 002 2h2",
  vol: "M4 9v6h4l5 4V5L8 9zM17 9a4 4 0 010 6",
  share: "M12 15V3M7 8l5-5 5 5M5 13v6a2 2 0 002 2h10a2 2 0 002-2v-6",
  redo: "M20 12a8 8 0 11-3-6.2M20 4v5h-5",
  stop: "M7 7h10v10H7z",
  x: "M6 6l12 12M18 6L6 18",
  menu: "M4 7h16M4 12h16M4 17h16",
  sun: "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z",
  monitor: "M4 4h16a1 1 0 011 1v10a1 1 0 01-1 1H4a1 1 0 01-1-1V5a1 1 0 011-1zM9 20h6M12 16v4",
  check: "M5 12l5 5 9-10",
  back: "M15 5l-7 7 7 7",
};

export default function Icon({ name, className = "" }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={`w-[18px] h-[18px] shrink-0 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}

export function Mark({ size = 26, className = "" }) {
  return (
    <img
      src="/vexon-logo.png"
      alt="Vexon"
      width={size}
      height={size}
      className={`shrink-0 object-cover ${className}`}
      style={{ width: size, height: size, borderRadius: Math.round(size * 0.24) }}
    />
  );
}
