/* Could the stacked fund close? The answer, then the questions it is made
 * of, each with its documents; the fund's size over time and its sisters'.
 * Every figure and every sentence of judgement comes from `fund.py`. */

import { useMemo } from "react";

import { Lines, monthTicks } from "@/charts/Lines";
import { Callout, Note, Panel, cx } from "@/components/ui";
import { day, frDate, signedRate } from "@/lib/format";
import type { FundCheck as FundCheckData } from "@/lib/savings";

import { H3, Small, Verdict } from "./parts";

export function FundCheck({ f }: { f: FundCheckData }) {
  return (
    <Panel id="p-fund" title="RSST peut-il fermer ?"
           hint={`Taille au ${frDate(f.as_of)} · équipe, structure et porteurs relus le ${frDate(f.checked)}`}>
      <div className="space-y-2">
        {f.alerts.map((a) => <Callout key={a} tone="warn">{a}</Callout>)}
        {f.reread && (
          <Callout tone="warn">Un rapport du fonds est paru depuis la dernière relecture : <code>/due-diligence</code>, en session Claude Code, le relit.</Callout>
        )}
      </div>
      <p className={cx("max-w-[70ch] text-[17px] font-semibold leading-snug text-ink", (f.alerts.length > 0 || f.reread) && "mt-3")}>{f.headline.text}</p>
      <Verdict of={f.verdict} />
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Size f={f} />
        <Family f={f} />
      </div>
      <h3 className="mt-6 text-[14px] font-semibold text-ink">Ce qu'aucun document ne dit</h3>
      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-[13.5px] text-ink-2">
        {f.unknown.map((u) => <li key={u}>{u}</li>)}
      </ul>
      <Note>
        {f.watched.page && f.watched.filings
          ? <>« Rafraîchir » relit la taille des fonds, leur page et les dépôts à la SEC, où une fermeture s'annonce (dernière lecture le {frDate(f.watched.filings)}).
              Un dépôt n'est reconnu que si son nom de fichier porte celui du fonds ou de la gamme. </>
          : <>Pas encore de lecture automatique : « Rafraîchir », ou <code>python -m pms --fund</code>. </>}
        Le reste se relit avec <code>/due-diligence</code>.
      </Note>
    </Panel>
  );
}

function Size({ f }: { f: FundCheckData }) {
  const xs = useMemo(() => f.sizes.map((p) => day(p.date).getTime()), [f]);
  return (
    <div id="fund-size" className="min-w-0">
      <H3 sub="Actifs en millions de dollars : un point par rapport publié, puis un par lecture. Le tireté est la taille sous laquelle les fonds ferment.">La taille du fonds</H3>
      <div className="mt-2">
        <Lines xs={xs} height={220}
               series={[{ key: "assets", name: "RSST", color: "var(--s0)", width: 2.5, values: f.sizes.map((p) => p.assets) }]}
               format={(v) => v.toFixed(0)}
               tipFormat={(v) => `${v.toFixed(0)} M$`}
               xLabel={(i) => frDate(f.sizes[i].date)}
               xTicks={(w) => monthTicks(xs, w, 64)}
               refs={[{ value: f.threshold, color: "var(--axis)", dash: true }]}
               ariaLabel="Actifs de RSST en millions de dollars" />
      </div>
    </div>
  );
}

function Family({ f }: { f: FundCheckData }) {
  return (
    <div id="fund-family" className="min-w-0">
      <H3 sub={`En millions de dollars ; variation depuis le ${frDate(f.family_before)}, bourse comprise.`}>Ses fonds frères</H3>
      <Small head={["", "Avant", "Actifs", "Variation"]}>
        {f.family.map((x) => (
          <tr key={x.ticker} className="border-b border-hairline last:border-0" title={`au ${frDate(x.date)}`}>
            <td className="py-2 pr-2"><span className="font-medium">{x.ticker}</span> <span className="text-[12px] text-muted">{x.what}</span></td>
            <td className="num py-2 pl-2 text-right text-muted">{x.before.toFixed(0)}</td>
            <td className={cx("num py-2 pl-2 text-right", x.small && "font-semibold text-critical")}>{x.assets.toFixed(0)}</td>
            <td className="num whitespace-nowrap py-2 pl-2 text-right">{x.change == null ? "—" : signedRate(x.change)}</td>
          </tr>
        ))}
      </Small>
    </div>
  );
}
