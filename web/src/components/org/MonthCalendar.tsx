import Link from "next/link";
import { WEEKDAYS, monthGrid, monthLabel, monthParam, shiftMonth, today, ymd } from "@/lib/calendar";

/**
 * A month of days. Editable: each future day is a checkbox (ticked = not available), saved with the form around it. Read-only: unavailable days
 * are crossed out. The previous and next month are plain links, so it works without scripts.
 */
export function MonthCalendar({ y, m, blocked, editable, basePath, now }: { y: number; m: number; blocked: Set<string>; editable?: boolean; basePath: string; now?: Date }) {
  const floor = today(now);
  const prev = shiftMonth(y, m, -1);
  const next = shiftMonth(y, m, 1);
  const cur = floor.slice(0, 7);
  const canPrev = monthParam(prev) >= cur;
  return (
    <div className="cal">
      <div className="cal-head">
        {canPrev ? <Link href={`${basePath}?m=${monthParam(prev)}`} className="btn btn-quiet btn-sm" aria-label="Mois précédent" prefetch={false}>←</Link> : <span className="btn btn-quiet btn-sm cal-off" aria-hidden="true">←</span>}
        <h3 className="cal-title" aria-live="polite">{monthLabel(y, m)}</h3>
        <Link href={`${basePath}?m=${monthParam(next)}`} className="btn btn-quiet btn-sm" aria-label="Mois suivant" prefetch={false}>→</Link>
      </div>
      <div className="cal-grid" role="grid" aria-label={monthLabel(y, m)}>
        {WEEKDAYS.map((d) => <div key={d} className="cal-wd" role="columnheader">{d}</div>)}
        {monthGrid(y, m).flat().map((d, i) => {
          if (d === null) return <div key={`e${i}`} className="cal-empty" />;
          const date = ymd(y, m, d);
          const past = date < floor;
          const off = blocked.has(date);
          if (!editable) return <div key={date} className={`cal-day${off ? " cal-blocked" : ""}${past ? " cal-past" : ""}`} role="gridcell" aria-label={`${d} ${monthLabel(y, m)}${off ? ", indisponible" : ""}`}>{d}{off && <span className="sr-only"> indisponible</span>}</div>;
          return (
            <label key={date} className={`cal-day cal-pick${past ? " cal-past" : ""}`}>
              <input type="checkbox" name="day" value={date} defaultChecked={off} disabled={past} aria-label={`${d} ${monthLabel(y, m)} : indisponible`} />
              <span>{d}</span>
            </label>
          );
        })}
      </div>
    </div>
  );
}
