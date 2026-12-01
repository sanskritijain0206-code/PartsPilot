// Decorative page background: flowing blue waves and floating glowing dots (purely visual).
const DOTS = [
  [8, 22, 3, 0], [14, 68, 2, 1.2], [22, 40, 2, 2.1], [31, 85, 3, 0.6], [38, 15, 2, 2.8], [47, 55, 2, 1.7],
  [55, 30, 3, 0.3], [61, 78, 2, 2.4], [69, 12, 2, 1.1], [74, 48, 3, 3.1], [82, 25, 2, 0.9], [88, 70, 3, 1.9],
  [93, 40, 2, 2.6], [5, 90, 2, 1.4], [50, 92, 2, 0.2], [27, 8, 2, 3.4],
] as const;

export default function Backdrop({ intensity = "normal" }: { intensity?: "normal" | "hero" }) {
  const hero = intensity === "hero";
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <svg
        className="absolute -right-24 top-0 h-full"
        style={{ width: hero ? "62%" : "46%", animation: "wave-drift 14s ease-in-out infinite", opacity: hero ? 1 : 0.55 }}
        viewBox="0 0 600 900"
        preserveAspectRatio="xMaxYMid slice"
      >
        <defs>
          <linearGradient id="pp-wave-a" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="var(--wave-1)" stopOpacity="0.55" />
            <stop offset="100%" stopColor="var(--wave-2)" stopOpacity="0.25" />
          </linearGradient>
          <linearGradient id="pp-wave-b" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="var(--wave-2)" stopOpacity="0.6" />
            <stop offset="100%" stopColor="var(--wave-3)" stopOpacity="0.35" />
          </linearGradient>
          <linearGradient id="pp-wave-c" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--wave-3)" stopOpacity="0.45" />
            <stop offset="100%" stopColor="var(--wave-2)" stopOpacity="0.15" />
          </linearGradient>
        </defs>
        <path fill="url(#pp-wave-a)" d="M600 0H260c-80 90 40 170-20 280s-160 150-90 290 220 150 180 330h270z" />
        <path fill="url(#pp-wave-b)" d="M600 60H380c-70 80 30 160-30 260s-130 160-60 280 170 160 140 300h170z" />
        <path fill="url(#pp-wave-c)" d="M600 140H470c-50 70 20 140-20 230s-90 140-40 240 120 150 100 290h90z" />
      </svg>
      <div
        className="absolute -left-40 bottom-[-20%] h-[520px] w-[520px] rounded-full blur-3xl"
        style={{ background: "radial-gradient(circle, rgba(47,107,255,0.25), transparent 70%)" }}
      />
      {DOTS.map(([left, top, size, delay], i) => (
        <span
          key={i}
          className="absolute rounded-full"
          style={{
            left: `${left}%`,
            top: `${top}%`,
            width: size * 2,
            height: size * 2,
            background: "var(--dot)",
            boxShadow: "0 0 8px var(--dot)",
            animation: `float-dot ${5 + (i % 4)}s ease-in-out ${delay}s infinite`,
          }}
        />
      ))}
    </div>
  );
}
