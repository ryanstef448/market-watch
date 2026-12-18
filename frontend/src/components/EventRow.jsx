import { Link } from 'react-router-dom'
import MoveBar, { ImpactDots } from './MoveBar.jsx'
import { eventLabel, pct, shortDate, timeET } from '../lib/format.js'

export default function EventRow({ event: e, showTicker = true }) {
  const time = timeET(e.occurred_at)
  return (
    <article className="tape-row">
      <div className="when">
        {shortDate(e.occurred_at)}
        <small>{time || e.occurred_at.slice(0, 4)}</small>
      </div>
      <div className="what">
        {e.url ? (
          <a className="headline" href={e.url} target="_blank" rel="noreferrer">
            {e.headline}
          </a>
        ) : (
          <span className="headline">{e.headline}</span>
        )}
        <div className="meta">
          {showTicker && (
            <Link className="ticker-link" to={`/t/${e.ticker}`}>
              {e.ticker}
            </Link>
          )}
          <span className={e.source === '8k' ? 'source-8k' : undefined}>
            {e.source === '8k' ? `${eventLabel(e.type)} (8-K filing)` : eventLabel(e.type)}
          </span>
          {e.abn_d1 !== null && e.abn_d1 !== undefined && (
            <span title="Next-session move minus the S&P 500 (SPY) over the same day">
              {pct(e.abn_d1)} vs market
            </span>
          )}
          <ImpactDots impact={e.impact} />
        </div>
      </div>
      <div className="moves">
        <MoveBar label="1d" value={e.ret_d1} title="From the prior close to the first close after the event" />
        <MoveBar label="5d" value={e.ret_d5} scale={0.15} title="From the prior close to five sessions later" />
      </div>
    </article>
  )
}
