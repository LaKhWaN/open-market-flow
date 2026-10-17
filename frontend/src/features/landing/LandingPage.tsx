import { type CSSProperties, type ReactNode, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { themeLabel, useTheme } from "../../lib/theme";
import { FlowBoard } from "../flow/FlowBoard";
import { DESIGN } from "../flow/layout";
import { generateMockMarket } from "../flow/mock";
import { DARK, DISPLAY, fmtPct, LIGHT, MONO, PaletteContext } from "../flow/theme";
import "./landing.css";

const REPO = "https://github.com/LaKhWaN/open-market-flow";
const PROFILE = "https://github.com/LaKhWaN";
const EMAIL = "upenderlakhwan@gmail.com";

/** `/`: what Open Market Flow is, how it works, FAQ and contact, with the way into the app. */
export function LandingPage() {
  const { pref, theme, cycle } = useTheme();
  const C = theme === "dark" ? DARK : LIGHT;
  const vars = {
    "--lp-paper": C.paper,
    "--lp-card": C.card,
    "--lp-ink": C.ink,
    "--lp-on-ink": C.onInk,
    "--lp-muted": C.muted,
    "--lp-grid": C.grid,
    "--lp-bull": C.bull,
    "--lp-bear": C.bear,
    "--lp-bull-soft": C.bullSoft,
    "--lp-bear-soft": C.bearSoft,
    "--lp-shadow": C.shadow,
    "--lp-mono": MONO,
    "--lp-display": DISPLAY,
  } as CSSProperties;
  const market = useMemo(() => generateMockMarket(20261014), []);

  return (
    <PaletteContext.Provider value={C}>
      <div className="lp" style={{ ...vars, colorScheme: theme }}>
        <header className="lp-nav">
          <div className="lp-wrap">
            <Link to="/" className="lp-logo" aria-label="Open Market Flow home">
              <Mark />
              OPEN MARKET FLOW
            </Link>
            <nav aria-label="Page" className="lp-links">
              <a href="#features">Features</a>
              <a href="#how">How it works</a>
              <a href="#faq">FAQ</a>
              <a href="#contact">Contact</a>
            </nav>
            <span className="lp-spacer" />
            <button type="button" className="lp-btn lp-btn-small is-secondary" onClick={cycle}>
              {themeLabel(pref, theme)}
            </button>
            <Link to="/dashboard" className="lp-btn lp-btn-small">
              Dashboard
            </Link>
          </div>
        </header>

        <main>
          <section aria-label="Introduction" className="lp-hero">
            <div className="lp-wrap">
              <span className="lp-kicker lp-rise">
                <span className="lp-dot" aria-hidden="true" />
                <b>OPEN SOURCE</b> · SELF-HOSTED · FREE
              </span>
              <h1 className="lp-rise lp-rise-2">
                See where the F&amp;O market is <span className="lp-up">flowing</span>, minute by{" "}
                <span className="lp-down">minute</span>.
              </h1>
              <p className="lp-lead lp-rise lp-rise-3">
                Open Market Flow ranks all ~200 NSE F&amp;O stocks every minute by clean, one-sided strength, maps
                rule-based order-block zones and liquidity, and puts the whole market on one live board. It runs on
                your own computer with your own broker account. Every formula is published.
              </p>
              <div className="lp-ctas lp-rise lp-rise-4">
                <Link to="/flow" className="lp-btn lp-btn-primary">
                  Open the flow board →
                </Link>
                <Link to="/dashboard" className="lp-btn">
                  Dashboard
                </Link>
                <a href={REPO} className="lp-btn" target="_blank" rel="noreferrer">
                  <GitHubIcon /> View on GitHub
                </a>
              </div>
              <Preview market={market} />
            </div>
            <Ticker market={market} />
          </section>

          <div className="lp-wrap">
            <div className="lp-stats" role="list" aria-label="At a glance">
              {[
                ["213", "F&O stocks ranked"],
                ["1 min", "boards from finished candles"],
                ["1 s", "live prices & indices"],
                ["0", "repainting"],
                ["₹0", "subscription"],
                ["100%", "methodology published"],
              ].map(([big, small]) => (
                <div key={small} className="lp-stat" role="listitem">
                  <strong>{big}</strong>
                  <span>{small}</span>
                </div>
              ))}
            </div>
          </div>

          <Section id="features" label="Features" eyebrow="What you get" title="One page for the whole F&O market.">
            <p className="lp-sub">
              Built for the first hour of the day and every minute after: what is moving, how cleanly, where the
              structure is and where the idea would be wrong.
            </p>
            <div className="lp-grid">
              {FEATURES.map((f) => (
                <article key={f.title} className="lp-card">
                  <span className={f.bear ? "lp-icon is-bear" : "lp-icon"} aria-hidden="true">
                    {f.icon}
                  </span>
                  <h3>{f.title}</h3>
                  <p>{f.text}</p>
                </article>
              ))}
            </div>
          </Section>

          <Section id="how" label="How it works" eyebrow="How it works" title="Three steps, then it runs itself.">
            <ol className="lp-steps">
              <li>
                <h3>Connect your broker</h3>
                <p>
                  Paste a free, read-only Upstox analytics token (valid for a year) into a local file. No daily login,
                  no orders, nothing leaves your machine except calls to your broker.
                </p>
              </li>
              <li>
                <h3>It prepares each morning</h3>
                <p>
                  Before the open it downloads the F&amp;O universe, ~50 days of daily history, average ranges,
                  previous closes and the exchange ban list, so the first board is ready at 09:16.
                </p>
              </li>
              <li>
                <h3>Watch, record, replay</h3>
                <p>
                  From 09:15 to 15:30 the boards re-rank every minute and prices tick every second. Every session is
                  recorded, so you can replay any day minute by minute, exactly as it looked.
                </p>
              </li>
            </ol>
            <pre className="lp-code" aria-label="Quick start">
              <span className="c"># needs Docker; synthetic data works without a broker account</span>
              {"\n"}git clone {REPO}.git{"\n"}cd open-market-flow && docker compose up -d{"\n"}
              <span className="c"># then open http://127.0.0.1:8000</span>
            </pre>
          </Section>

          <Section id="principles" label="Principles" eyebrow="Principles" title="Opinionated about the method. Honest about the limits.">
            <div className="lp-principles">
              {PRINCIPLES.map((p) => (
                <div key={p.title} className="lp-card">
                  <h3>{p.title}</h3>
                  <p>{p.text}</p>
                </div>
              ))}
            </div>
            <table className="lp-table">
              <caption className="sr-only">Typical paid intraday terminals compared with Open Market Flow</caption>
              <thead>
                <tr>
                  <th scope="col" />
                  <th scope="col">Typical paid terminal</th>
                  <th scope="col">Open Market Flow</th>
                </tr>
              </thead>
              <tbody>
                {COMPARISON.map(([row, them, us]) => (
                  <tr key={row}>
                    <th scope="row">{row}</th>
                    <td>{them}</td>
                    <td className="is-us">{us}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Section>

          <Section id="faq" label="FAQ" eyebrow="FAQ" title="Questions people ask first.">
            <div className="lp-faq">
              {FAQ.map(([q, a]) => (
                <details key={q} role="group">
                  <summary>{q}</summary>
                  <p>{a}</p>
                </details>
              ))}
            </div>
          </Section>

          <Section id="contact" label="Contact" eyebrow="Contact" title="Found a bug? Want a feature? Say hello.">
            <div className="lp-contact">
              <a className="lp-card" href={`${REPO}/issues`} target="_blank" rel="noreferrer">
                <span className="lp-icon" aria-hidden="true">
                  <GitHubIcon />
                </span>
                <h3>Open an issue</h3>
                <p>Bugs, broker adapters and feature requests. Please don't paste tokens or screenshots of live prices.</p>
              </a>
              <a className="lp-card" href={`${REPO}/discussions`} target="_blank" rel="noreferrer">
                <span className="lp-icon" aria-hidden="true">
                  <ChatIcon />
                </span>
                <h3>Start a discussion</h3>
                <p>Questions about the methodology, setups that worked for you, or ideas for the next release.</p>
              </a>
              <a className="lp-card" href={PROFILE} target="_blank" rel="noreferrer">
                <span className="lp-icon" aria-hidden="true">
                  <PersonIcon />
                </span>
                <h3>Reach the maintainer</h3>
                <p>@LaKhWaN on GitHub. Contributions welcome: start with a broker adapter or a good-first-issue.</p>
              </a>
              <a className="lp-card" href={`mailto:${EMAIL}`}>
                <span className="lp-icon" aria-hidden="true">
                  <MailIcon />
                </span>
                <h3>Email me</h3>
                <p>
                  {EMAIL}
                  <br />
                  For anything that doesn&apos;t fit an issue. Never send tokens or account details.
                </p>
              </a>
            </div>
            <div className="lp-final">
              <h2>The market is moving. See how.</h2>
              <div className="lp-ctas">
                <Link to="/flow" className="lp-btn lp-btn-primary">
                  Open the flow board →
                </Link>
                <Link to="/dashboard" className="lp-btn">
                  Dashboard
                </Link>
              </div>
            </div>
          </Section>
        </main>

        <footer className="lp-footer">
          <div className="lp-wrap">
            <nav aria-label="Footer">
              <Link to="/methodology">Methodology</Link>
              <Link to="/replay">Replay</Link>
              <Link to="/journal">Journal</Link>
              <a href={REPO} target="_blank" rel="noreferrer">
                GitHub
              </a>
              <a href={`${REPO}/blob/main/LICENSE`} target="_blank" rel="noreferrer">
                License
              </a>
              <a href={`mailto:${EMAIL}`}>{EMAIL}</a>
            </nav>
            <p>
              Open Market Flow is a market analytics tool, not investment advice. Order blocks, zones and levels are
              rule-based chart interpretations, not evidence of anyone&apos;s orders. Equity derivatives carry a high risk
              of loss. Market data comes from your own broker account and stays on your machine; don&apos;t
              redistribute it. The preview above uses synthetic data.
            </p>
          </div>
        </footer>
      </div>
    </PaletteContext.Provider>
  );
}

function Section({ id, label, eyebrow, title, children }: { id: string; label: string; eyebrow: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-label={label} className="lp-section">
      <div className="lp-wrap">
        <div className="lp-eyebrow">{eyebrow}</div>
        <h2>{title}</h2>
        {children}
      </div>
    </section>
  );
}

/** The real flow board on a synthetic day, scaled into a window frame. Decorative: the button opens the real one. */
function Preview({ market }: { market: ReturnType<typeof generateMockMarket> }) {
  const host = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(1100);
  useLayoutEffect(() => {
    const el = host.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const scale = w / DESIGN.width;
  const shown = 0.72; // crop the bottom: the bearish half sits under the fade
  return (
    <div className="lp-window lp-rise lp-rise-4">
      <div className="lp-window-bar" aria-hidden="true">
        <i />
        <i />
        <i />
        <span>open-market-flow · /flow · synthetic demo day</span>
      </div>
      <div ref={host} className="lp-preview" aria-hidden="true" style={{ height: DESIGN.height * scale * shown, overflow: "hidden" }}>
        <div style={{ transform: `scale(${scale})`, transformOrigin: "0 0", width: DESIGN.width }}>
          <FlowBoard market={market} hovered={null} onHover={() => {}} onOpen={() => {}} />
        </div>
      </div>
      <div className="lp-window-cta">
        <Link to="/flow" className="lp-btn lp-btn-primary" tabIndex={-1}>
          Open the live board →
        </Link>
      </div>
    </div>
  );
}

function Ticker({ market }: { market: ReturnType<typeof generateMockMarket> }) {
  const items = [...market.bullish.slice(0, 12), ...market.bearish.slice(0, 12)];
  const row = items.map((s) => (
    <span key={s.symbol}>
      {s.symbol}
      <b style={{ color: (s.pct ?? 0) >= 0 ? "var(--lp-bull)" : "var(--lp-bear)" }}>{fmtPct(s.pct)}</b>
    </span>
  ));
  return (
    <div className="lp-ticker" aria-hidden="true">
      <div className="lp-ticker-track">
        {row}
        {row.map((r, i) => (
          <span key={`dup-${i}`}>{r.props.children}</span>
        ))}
      </div>
    </div>
  );
}

const svg = (d: ReactNode) => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
    {d}
  </svg>
);

const FEATURES: { title: string; text: string; icon: ReactNode; bear?: boolean }[] = [
  {
    title: "Flow board",
    text: "Every stock's intraday path flows into a ranked volume column and on into the top 20 cards each side, growing from small cards to wide charts for the top three.",
    icon: svg(<path d="M3 17c4 0 5-10 9-10s5 6 9 6M3 7h3M18 17h3" />),
  },
  {
    title: "Order blocks & liquidity",
    text: "Rule-based zones from displacement and structure breaks, liquidity sweeps, invalidation levels, and every zone of the day drawn where it formed.",
    icon: svg(<path d="M4 15h16M4 9h16M8 9v6M16 9v6" />),
    bear: true,
  },
  {
    title: "Breadth & sector flow",
    text: "Bullish, bearish and choppy counts, advances and declines, the leading and lagging sectors and a dot for every F&O stock.",
    icon: svg(<path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />),
  },
  {
    title: "Live index strip",
    text: "NIFTY 50, BANK NIFTY, SENSEX, FIN NIFTY, MIDCAP SELECT and INDIA VIX every second, with an overall market mood.",
    icon: svg(<path d="M3 12h4l3-8 4 16 3-8h4" />),
  },
  {
    title: "OI build-up & relative volume",
    text: "Long and short build-up from futures OI, and volume against each stock's own 20-day average for the time of day.",
    icon: svg(<path d="M12 3v18M5 10l7-7 7 7" />),
  },
  {
    title: "Replay & backfill",
    text: "Every session is recorded tick by tick. Replay any day minute by minute, or rebuild a day you missed from 1-minute history.",
    icon: svg(<path d="M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 8v4l3 2" />),
    bear: true,
  },
  {
    title: "Trading journal",
    text: "Log your trades, tag your setups and see P&L per trade, win rate and a monthly calendar. Stored only on your machine.",
    icon: svg(<path d="M5 4h11l3 3v13H5zM9 9h6M9 13h6M9 17h3" />),
  },
  {
    title: "Phone-ready, light & dark",
    text: "A stacked phone layout with board tabs and a bottom sheet, search, keyboard-friendly navigation and both themes.",
    icon: svg(<path d="M8 3h8v18H8zM11 18h2" />),
  },
];

const PRINCIPLES = [
  {
    title: "Open",
    text: "Every number has a written, testable definition. The methodology page is generated from the same config the engine runs, so docs can't drift from code.",
  },
  {
    title: "Point-in-time correct",
    text: "At any minute the engine uses only data that existed at that minute. Nothing repaints, and a replay shows exactly what was knowable then.",
  },
  {
    title: "Self-hosted",
    text: "No accounts, no tracking, no servers of ours. Your broker token, recordings and journal stay on your computer.",
  },
  {
    title: "Not advice",
    text: "No trade calls, no price objectives, no tips. It shows reference and invalidation levels and calls them nothing more. You decide.",
  },
];

const COMPARISON: [string, string, string][] = [
  ["Price", "₹ thousands a year", "Free"],
  ["Rules", "Mostly hidden", "Published, testable"],
  ["Your data", "On their servers", "On your machine"],
  ["Replay past days", "Rare", "Every recorded day"],
  ["Source code", "Closed", "Open (Apache-2.0)"],
];

const FAQ: [string, string][] = [
  ["Is it free?", "Yes. The software is open source, and Upstox offers its market-data APIs free to account holders. You run it on your own computer, so there is nothing to subscribe to."],
  ["Do I need a broker account?", "For live data, yes: an Upstox account and a free read-only analytics token. Without one you can still explore everything on synthetic data."],
  ["Which brokers are supported?", "Upstox today. The broker layer is a small adapter with a published template and conformance tests, so more brokers can be added by the community."],
  ["Is this investment advice?", "No. It is an analytics tool. It never tells you what to trade and shows no price objectives. Order blocks and levels are rule-based chart interpretations, not evidence of anyone's orders."],
  ["Does it place orders?", "Never. It only reads market data. It has no order-placing code at all."],
  ["Where is my data stored?", "On your machine only: your token in a local file, recordings and the journal under ./var. Nothing is sent anywhere except requests to your broker."],
  ["Why does the board update every minute, not every second?", "Rankings, zones and breakouts are defined on finished candles; recomputing them mid-candle would make them flicker. Prices and indices update every second; the ranking settles once per minute."],
  ["Can I use it on my phone?", "Yes. The layout adapts to phones. To reach it away from your computer, put it behind a password (built-in LAN password or a tunnel with basic auth) or use a private VPN such as Tailscale."],
  ["Can I host it for other people?", "Please don't. Live exchange data is licensed for your own use, so each person should run their own copy with their own broker account."],
  ["How can I contribute?", "Open an issue or a pull request on GitHub. A new broker adapter, a translation of the methodology or a good-first-issue are great places to start."],
];

function Mark() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M2 16c4 0 5-9 10-9s6 5 10 5" fill="none" stroke="var(--lp-bull)" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M2 19c4 0 6-3 10-3s6 2 10 2" fill="none" stroke="var(--lp-bear)" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}

function GitHubIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M8 0C3.58 0 0 3.58 0 8a8 8 0 0 0 5.47 7.59c.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.06-.49.06-.49.8.06 1.23.83 1.23.83.72 1.22 1.87.87 2.33.67.07-.52.28-.87.5-1.07-1.78-.2-3.65-.89-3.65-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.66 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
    </svg>
  );
}

function MailIcon() {
  return svg(<path d="M3 6h18v12H3zM3 7l9 6 9-6" />);
}

function ChatIcon() {
  return svg(<path d="M4 5h16v11H9l-5 4z" />);
}

function PersonIcon() {
  return svg(<path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1-4 4-6 8-6s7 2 8 6" />);
}
