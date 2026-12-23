/* What the two panels on the stacked fund share: a heading, a small table,
 * and a verdict cut into the questions it is made of. */

import type { ReactNode } from "react";

import { cx } from "@/components/ui";
import type { Answer } from "@/lib/savings";

const TONE: Record<string, string> = { good: "text-good", warn: "text-warn", bad: "text-critical" };
const MARK: Record<string, string> = { good: "✓", warn: "~", bad: "✗" };
export const TH = "border-b border-hairline text-[11.5px] font-semibold uppercase tracking-[0.06em] text-muted";

export function H3({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <>
      <h3 className="text-[14px] font-semibold text-ink">{children}</h3>
      {sub && <p className="mt-0.5 text-[12.5px] text-muted">{sub}</p>}
    </>
  );
}

export function Small({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="mt-2 overflow-x-auto">
      <table className="w-full min-w-[300px] border-collapse text-[12.5px] sm:text-[13px]">
        <thead><tr className={TH}>{head.map((h, i) => <th key={i} className={i ? "py-2 pl-2 text-right" : "py-2 pr-2 text-left"}>{h}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export function Verdict({ of }: { of: Answer[] }) {
  return (
    <ul className="mt-3 divide-y divide-hairline border-y border-hairline">
      {of.map((v) => (
        <li key={v.id} className="grid gap-x-5 gap-y-0.5 py-2.5 md:grid-cols-[minmax(0,17rem)_minmax(0,1fr)]">
          <div className="min-w-0 text-[13.5px]">
            <div className="text-muted">{v.question}</div>
            <div className={cx("font-semibold", TONE[v.tone])}><span aria-hidden>{MARK[v.tone]} </span>{v.answer}</div>
          </div>
          <div className="min-w-0 text-[13.5px] leading-relaxed text-ink-2">
            <p>{v.text}</p>
            {v.sources && (
              <p className="text-[12px] text-muted">
                {v.sources.map((s, i) => (
                  <span key={s.url}>{i > 0 && " · "}<a href={s.url} target="_blank" rel="noreferrer" className="underline decoration-hairline-2 underline-offset-2 hover:text-ink">{s.name}</a></span>
                ))}
              </p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
