/* Is the stacked fund doing its job? The title is a question, so the panel
 * opens on its answer, then the five questions it is made of. Two charts,
 * never one: what a franc became (in francs), and what the second franc
 * did (above cash, where the exchange rate drops out). Every figure and
 * every sentence of judgement comes from `stacked.py`. */

import { useMemo, useState, type ReactNode } from "react";

import { Lines, monthTicks } from "@/charts/Lines";
import { Dot, Note, Panel, Reveal, Segmented, cx } from "@/components/ui";
import { chf, day, frDate, monthLabel, signedRate } from "@/lib/format";
import type { IndexLine, Savings, Stacked, StackedLine, StackedRead, TrendPeriods as TrendPeriodsData, TrendRead } from "@/lib/savings";

type View = "value" | "pocket";
type LineKey = StackedLine | IndexLine;
interface Line { key: LineKey; name: string; color: string; dash?: boolean; width: number; why: string }

const LINES: Record<View, Line[]> = {
  value: [
    { key: "fund", name: "RSST", color: "var(--s0)", width: 2.5, why: "le fonds, dividendes réinvestis" },
    { key: "stocks", name: "S&P 500 seul", color: "var(--s2)", width: 1.75, why: "sans le second franc" },
    { key: "replica", name: "Réplique", color: "var(--ink-2)", dash: true, width: 1.5,
      why: "S&P 500 + DBMF − bons du Trésor : le même montage avec un autre fonds trend" },
  ],
  pocket: [
    { key: "leg", name: "Poche trend de RSST", color: "var(--s0)", width: 2.5, why: "RSST sans son franc d'actions" },
    { key: "trend", name: "DBMF", color: "var(--s3)", width: 1.75, why: "un autre fonds trend, qui réplique SG CTA" },
    // Dashed: rebuilt between published figures, not a quoted price.
    { key: "sg_trend", name: "SG Trend", color: "var(--s0)", dash: true, width: 1.5,
      why: "l'indice des grands fonds trend, celui de la poche" },
    { key: "sg_cta", name: "SG CTA", color: "var(--s3)", dash: true, width: 1.5,
      why: "l'indice plus large que DBMF réplique" },
  ],
};

const TONE: Record<string, string> = { good: "text-good", warn: "text-warn", bad: "text-critical" };
const MARK: Record<string, string> = { good: "✓", warn: "~", bad: "✗" };
const TH = "border-b border-hairline text-[11.5px] font-semibold uppercase tracking-[0.06em] text-muted";
const NUM = "num whitespace-nowrap px-3 py-2 text-right";

function rateTone(v: number | null | undefined) {
  if (v == null) return "";
  return v > 0.0005 ? "text-good" : v < -0.0005 ? "text-critical" : "";
}

export function StackedFund({ s }: { s: Savings }) {
  const pack = s.stacked!;
  // Local, like "Empilé" on the curve: the same fund seen over another span,
  // and "since launch" is no window the page could carry.
  // Until a choice is made, a window too short to say anything (the
  // current month, the default) gives way to the fund's whole history.
  const [choice, setSpan] = useState<"window" | "launch" | null>(null);
  const span = choice ?? (pack.window?.short && pack.launch && !pack.launch.short ? "launch" : "window");
  const st = (span === "launch" ? pack.launch : pack.window) ?? pack.window;

  const title = "RSST fait-il son travail ?";
  if (pack.missing || !st) {
    return (
      <Panel id="p-stacked" title={title}>
        <Note className="mt-0">Les séries du fonds et de ses composantes ne sont pas capturées : « Rafraîchir », ou <code>python -m pms --benchmarks</code>.</Note>
        {pack.periods && <TrendPeriods p={pack.periods} />}
      </Panel>
    );
  }
  const toggle = pack.launch && !pack.launch.short && (
    <Segmented size="sm" label="Période du fonds" value={span} onChange={(id) => setSpan(id as "window" | "launch")}
               options={[{ id: "window", label: "Fenêtre" },
                         { id: "launch", label: "Depuis le lancement", title: `depuis le ${frDate(pack.launch.since!)}` }]} />
  );
  if (st.short) {
    return (
      <Panel id="p-stacked" title={title} actions={toggle}>
        <Note className="mt-0">
          {st.days ?? 0} jours de cotation sur la fenêtre : trop peu pour une volatilité ou une régression (40 au moins).
          {toggle && " « Depuis le lancement » lit le fonds sur toute son histoire."}
        </Note>
        {pack.position && <Position pos={pack.position} />}
        {pack.periods && <TrendPeriods p={pack.periods} />}
      </Panel>
    );
  }

  const gap = st.gap!;
  const fit = st.regression;
  return (
    <Panel id="p-stacked" title={title} actions={toggle}
           hint={`${frDate(st.from!)} → ${frDate(st.to!)} · ${st.days} jours de cotation`}>
      <p className="max-w-[70ch] text-[17px] font-semibold leading-snug text-ink">{st.headline!.text}</p>
      <ul className="mt-3 divide-y divide-hairline border-y border-hairline">
        {st.verdict!.map((v) => (
          <li key={v.id} className="grid gap-x-5 gap-y-0.5 py-2.5 md:grid-cols-[minmax(0,17rem)_minmax(0,1fr)]">
            <div className="min-w-0 text-[13.5px]">
              <div className="text-muted">{v.question}</div>
              <div className={cx("font-semibold", TONE[v.tone])}><span aria-hidden>{MARK[v.tone]} </span>{v.answer}</div>
            </div>
            <p className="min-w-0 text-[13.5px] leading-relaxed text-ink-2">{v.text}</p>
          </li>
        ))}
      </ul>

      {pack.position && <Position pos={pack.position} />}
      <Curves st={st} />
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Years st={st} />
        {st.falls && <Falls falls={st.falls} />}
      </div>
      {pack.periods && <TrendPeriods p={pack.periods} />}

      <Reveal className="mt-4" summary="Méthode et mesures">
        <Note className="mt-2">
          Pour chaque franc, RSST tient un franc d'actions américaines et un franc de managed futures (trend), le second financé au taux des bons du Trésor.
          La <b className="text-ink-2">poche trend</b> est ce qui reste du fonds sans son franc d'actions, frais compris, rebalancé chaque jour.
          Elle se lit au-dessus du cash : le dollar, que le fonds et DBMF portent tous deux, s'y annule au lieu de les faire paraître semblables.
          La <b className="text-ink-2">réplique</b> refait le montage avec DBMF ; l'écart du fonds à sa réplique et celui de sa poche à DBMF sont donc un seul et même écart.
          « À ± près » : ce que le hasard seul peut produire 19 fois sur 20 sur une période aussi longue.
        </Note>
        <Note>
          Écart de suivi à la réplique : {(gap.error_pa * 100).toFixed(1)} % par an.
          {fit && <> Régression sur {fit.days} jours : bêta actions {fit.beta_stocks.toFixed(2)}, bêta trend {fit.beta_trend.toFixed(2)},
            alpha {signedRate(fit.alpha_pa)} par an, R² {fit.r2 == null ? "—" : fit.r2.toFixed(2)}.</>}
          {pack.sources && <> Sources : {Object.values(pack.sources).join(" ; ")}.</>}
        </Note>
      </Reveal>
    </Panel>
  );
}

function H3({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <>
      <h3 className="text-[14px] font-semibold text-ink">{children}</h3>
      {sub && <p className="mt-0.5 text-[12.5px] text-muted">{sub}</p>}
    </>
  );
}

/** The holder's own francs: what the same purchases would be worth elsewhere. */
function Position({ pos }: { pos: NonNullable<Stacked["position"]> }) {
  const alt = pos.instead;
  const gain = (
    <span className={rateTone(pos.pnl)}>{pos.pnl >= 0 ? "+" : "−"}{chf(Math.abs(pos.pnl), 0)} CHF ({pos.pnl_pct >= 0 ? "+" : ""}{pos.pnl_pct.toFixed(1)} %)</span>
  );
  if (!alt) {
    return <p className="mt-4 text-[13.5px]"><b>Ta position</b> : {chf(pos.value, 0)} CHF, {gain} latents sur le prix moyen d'achat.</p>;
  }
  const options = [
    { name: "En RSST", value: pos.value, sub: <>{gain} latents</> },
    ...([["Dans le S&P 500 seul", alt.stocks], ["Dans la réplique", alt.replica]] as const).map(([name, value]) => ({
      name, value,
      sub: <>{value >= pos.value ? "+" : "−"}{chf(Math.abs(value - pos.value), 0)} CHF par rapport à RSST</>,
    })),
  ];
  return (
    <div id="stacked-position" className="mt-5">
      <H3 sub={`Tes ${alt.purchases} achats depuis le ${frDate(alt.since)}, les mêmes jours et pour les mêmes montants, ventes comprises.`}>Et avec ton argent ?</H3>
      <div className="mt-2 grid gap-3 sm:grid-cols-3">
        {options.map((o) => (
          <div key={o.name} className="min-w-0 rounded-lg border border-hairline p-3">
            <div className="eyebrow">{o.name}</div>
            <div className="num mt-1 text-[18px] font-semibold">{chf(o.value, 0)} CHF</div>
            <div className="mt-0.5 text-[12px] text-muted">{o.sub}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Curves({ st }: { st: StackedRead }) {
  const [view, setView] = useState<View>("value");
  const rows = useMemo(() => st.rows ?? [], [st]);
  const xs = useMemo(() => rows.map((r) => day(r.date).getTime()), [rows]);
  const lines = LINES[view].filter((l) => rows.some((r) => r[l.key] != null));
  const stats = st.stats!;
  const yearly = stats.fund.annual != null;
  const rebuilt = view === "pocket" ? st.indices?.sg_trend ?? st.indices?.sg_cta : undefined;
  return (
    <div id="stacked-curves" className="mt-6">
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <H3 sub={view === "value" ? "En francs, dividendes réinvestis." : "Au-dessus du cash : l'apport du second franc, sans l'effet du dollar."}>
            {view === "value" ? "Ce que sont devenus 100 CHF" : "Ce qu'a fait le second franc"}
          </H3>
        </div>
        <Segmented size="sm" label="Courbe" value={view} onChange={(id) => setView(id as View)}
                   options={[{ id: "value", label: "100 CHF" }, { id: "pocket", label: "Poche trend" }]} />
      </div>
      <Lines xs={xs} height={260} zero={false}
             series={lines.map((l) => ({ key: l.key, name: l.name, color: l.color, dash: l.dash, width: l.width, values: rows.map((r) => r[l.key] ?? null) }))}
             format={(v) => v.toFixed(0)}
             tipFormat={(v) => v.toFixed(1)}
             xLabel={(i) => frDate(rows[i].date)}
             xTicks={(w) => monthTicks(xs, w, 64)}
             refs={[{ value: 100, color: "var(--axis)", dash: true }]}
             ariaLabel={view === "value" ? "100 CHF dans RSST, le S&P 500 et la réplique" : "La poche trend de RSST, DBMF et les indices SG, au-dessus du cash, base 100"} />
      <div className="-mx-4 mt-2 overflow-x-auto sm:-mx-5">
        <table className="w-full min-w-[560px] border-collapse text-[13px]">
          <thead>
            <tr className={TH}>
              <th className="px-4 py-2 text-left sm:px-5" />
              <th className="px-3 py-2 text-right">{yearly ? "Par an" : "Période"}</th>
              <th className="px-3 py-2 text-right">Volatilité</th>
              <th className="px-3 py-2 text-right">Pire baisse</th>
              <th className="px-3 py-2 text-right" title="corrélation au S&P 500, au-dessus du cash">Corr. S&amp;P</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => {
              const index = l.key === "sg_trend" || l.key === "sg_cta" ? st.indices![l.key]! : null;
              const f = index ?? stats[l.key as StackedLine];
              const rate = yearly ? f.annual : f.total;
              return (
                <tr key={l.key} className="border-b border-hairline last:border-0">
                  <td className="px-4 py-2 sm:px-5">
                    <span className="inline-flex items-center gap-1.5 font-medium">
                      {l.dash ? <i className="h-0.5 w-3.5 shrink-0" style={{ background: `linear-gradient(90deg, ${l.color} 40%, transparent 40% 60%, ${l.color} 60%)` }} /> : <Dot color={l.color} />}{l.name}
                    </span>
                    <div className="text-[11.5px] text-muted">{l.why}{index && !index.whole && ` ; depuis le ${frDate(index.from)}`}</div>
                  </td>
                  <td className={cx(NUM, rateTone(rate))}>{rate == null ? "—" : signedRate(rate)}</td>
                  <td className={NUM}>{(f.vol * 100).toFixed(1)} %</td>
                  <td className={cx(NUM, "text-critical")}>{signedRate(f.drawdown)}</td>
                  <td className={NUM}>{f.corr_stocks == null ? "—" : f.corr_stocks.toFixed(2)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rebuilt && (
        <Note>
          SG ne publie pas l'historique quotidien de ses indices : ils sont reconstitués (tirets). Leurs rendements publiés sont respectés
          exactement, {rebuilt.published} points sur la période, presque toujours des fins de mois. Entre deux, la forme vient de sept fonds américains gérés par des membres de ces indices.
          {rebuilt.check && <> Sans connaître le mois, ces fonds le retrouvent à {(rebuilt.check.error * 100).toFixed(1)} point près environ (corrélation {rebuilt.check.corr.toFixed(2)} sur {rebuilt.check.months} mois).</>}
          {" "}Rendement exact, volatilité et pire baisse approchées.
        </Note>
      )}
    </div>
  );
}

function Small({ head, children }: { head: ReactNode[]; children: ReactNode }) {
  return (
    <div className="mt-2 overflow-x-auto">
      <table className="w-full min-w-[300px] border-collapse text-[12.5px] sm:text-[13px]">
        <thead><tr className={TH}>{head.map((h, i) => <th key={i} className={i ? "py-2 pl-2 text-right" : "py-2 pr-2 text-left"}>{h}</th>)}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

function Cells({ of }: { of: number[] }) {
  return of.map((v, i) => <td key={i} className={cx("num whitespace-nowrap py-2 pl-2 text-right", rateTone(v))}>{signedRate(v)}</td>);
}

function Years({ st }: { st: StackedRead }) {
  return (
    <div className="min-w-0">
      <H3 sub="RSST et S&P 500 en francs ; la poche et DBMF au-dessus du cash.">Année par année</H3>
      <Small head={["", "RSST", "S&P 500", "Poche", "DBMF"]}>
        {st.years!.map((y) => (
          <tr key={y.year} className="border-b border-hairline last:border-0" title={`${frDate(y.from)} → ${frDate(y.to)}`}>
            <td className="py-2 pr-2">{y.year}{y.partial && <span className="text-muted"> (partielle)</span>}</td>
            <Cells of={[y.fund, y.stocks, y.leg, y.trend]} />
          </tr>
        ))}
      </Small>
    </div>
  );
}

function Falls({ falls }: { falls: NonNullable<StackedRead["falls"]> }) {
  return (
    <div className="min-w-0">
      <H3 sub="Tout au-dessus du cash. Une poche positive amortit la baisse.">Les pires mois du S&amp;P 500</H3>
      <Small head={["", "S&P 500", "RSST", "Poche", "DBMF"]}>
        {falls.worst.map((m) => (
          <tr key={m.month} className="border-b border-hairline">
            <td className="py-2 pr-2">{monthLabel(m.month)}</td>
            <Cells of={[m.stocks, m.fund, m.leg, m.trend]} />
          </tr>
        ))}
        <tr className="font-semibold">
          <td className="py-2 pr-2 font-normal text-muted">Moyenne des {falls.months} baisses</td>
          <Cells of={[falls.stocks, falls.fund, falls.leg, falls.trend]} />
        </tr>
      </Small>
    </div>
  );
}

/** A return already in % (12.3), signed; a gap between two is in points. */
function sp(v: number, unit = "%") {
  if (Math.abs(v) < 0.05) return `0.0 ${unit}`;
  return `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(1)} ${unit}`;
}

function pctTone(v: number) {
  return v >= 0.05 ? "text-good" : v <= -0.05 ? "text-critical" : "";
}

/** The pocket against its index, DBMF against its own, above cash, year by
 * year then cumulated: the same days as the curve. */
function TrendPeriods({ p }: { p: TrendPeriodsData }) {
  const cols: { key: keyof TrendRead; label: string; gap?: boolean }[] = [
    { key: "pocket", label: "Poche trend RSST" },
    { key: "sg_trend", label: "SG Trend" },
    { key: "gap_trend", label: "Poche − SG Trend", gap: true },
    { key: "dbmf", label: "DBMF" },
    { key: "sg_cta", label: "SG CTA" },
    { key: "gap_cta", label: "DBMF − SG CTA", gap: true },
  ];
  const cells = (r: TrendRead, strong = false) => cols.map((c) => (
    <td key={c.key} className={cx("num whitespace-nowrap px-3 py-2 text-right", c.gap && pctTone(r[c.key]), strong && "font-semibold")}>{sp(r[c.key], c.gap ? "pts" : "%")}</td>
  ));
  return (
    <div id="stacked-periods" className="mt-5">
      <H3 sub="Au-dessus du cash. SG Trend est l'indice de la poche de RSST ; SG CTA est celui que DBMF réplique.">
        Contre les indices des grands fonds trend
      </H3>
      <p className="mt-2 text-[13.5px]">{p.reading}</p>
      <div className="-mx-4 mt-2 overflow-x-auto sm:-mx-5">
        <table className="w-full min-w-[680px] border-collapse text-[13px]">
          <thead>
            <tr className="border-b border-hairline text-[11.5px] font-semibold uppercase tracking-[0.06em] text-muted">
              <th className="px-4 py-2 text-left sm:px-5">Période</th>
              {cols.map((c) => <th key={c.key} className="px-3 py-2 text-right">{c.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {p.rows.map((r) => (
              <tr key={r.period} className="border-b border-hairline" title={r.sources}>
                <td className="px-4 py-2 sm:px-5">{r.period}</td>
                {cells(r)}
              </tr>
            ))}
            <tr className="border-t-2 border-hairline-2">
              <td className="px-4 py-2 font-semibold sm:px-5">Cumul</td>
              {cells(p.total, true)}
            </tr>
          </tbody>
        </table>
      </div>
      {!p.daily && (
        <Note>
          La poche et DBMF sont calculés jour par jour, comme sur la courbe. SG ne publie pas l'historique de ses indices : les leurs sont
          rassemblés à la main (skill <code>analyse-poche-trend-rsst</code>), la source de chaque ligne au survol. {p.estimated && "Certaines cases sont déduites ou estimées : environ ±1 point par chiffre. "}
          {p.note}
        </Note>
      )}
    </div>
  );
}
