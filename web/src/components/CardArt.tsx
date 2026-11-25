/** The drawing of an hommage card: a candle that watches, or an olive branch that draws itself slowly. Decorative, so hidden from screen readers. */
export function CardArt({ template }: { template: string }) {
  if (template === "bougie") {
    return (
      <svg className="candle card-art" viewBox="0 0 54 120" aria-hidden="true" focusable="false">
        <circle className="glow" cx="27" cy="26" r="24" fill="#e8c98a" opacity=".45" />
        <path className="flame" d="M27 6c7 9 9 15 9 20a9 9 0 0 1-18 0c0-5 2-11 9-20z" fill="#f6d27a" />
        <path className="flame" d="M27 16c3 5 4 8 4 11a4 4 0 0 1-8 0c0-3 1-6 4-11z" fill="#fff3d0" />
        <rect x="26" y="34" width="2" height="9" rx="1" fill="#3a332a" />
        <rect x="14" y="42" width="26" height="74" rx="3" fill="#f3efe6" />
        <rect x="14" y="42" width="26" height="8" rx="3" fill="#e2dccd" />
      </svg>
    );
  }
  if (template === "olivier") {
    const leaves = [[34, 32, -35], [58, 40, 30], [80, 28, -35], [104, 38, 30], [128, 26, -35], [150, 36, 30]] as const;
    return (
      <svg className="olive card-art" viewBox="0 0 190 70" aria-hidden="true" focusable="false">
        <path pathLength={1} d="M6 50 C50 56 110 40 184 30" />
        {leaves.map(([x, y, r], i) => (
          <path key={i} className="leaf" pathLength={1} style={{ ["--i" as string]: i }} d={`M${x} ${y} q8 -10 18 -2 q-8 10 -18 2z`} transform={`rotate(${r} ${x} ${y})`} />
        ))}
      </svg>
    );
  }
  return null;
}
