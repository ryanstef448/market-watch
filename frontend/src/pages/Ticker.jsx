import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api.js'
import { pct } from '../lib/format.js'
import PriceChart from '../components/PriceChart.jsx'
import EventRow from '../components/EventRow.jsx'
import TradesTable from '../components/TradesTable.jsx'
import { Empty, ErrorState, Loading } from '../components/States.jsx'

const RANGES = [
  [90, '3M'],
  [180, '6M'],
  [365, '1Y'],
]

export default function Ticker() {
  const { symbol } = useParams()
  const [days, setDays] = useState(180)
  const [allTx, setAllTx] = useState(false)
  const { data, error, isLoading } = useQuery({
    queryKey: ['ticker', symbol, days],
    queryFn: () => apiGet(`/tickers/${symbol}`, { days }),
  })

  if (error) {
    return error.status === 404 ? (
      <Empty title={`No data for ${symbol.toUpperCase()}`}>
        Add it to <code>WATCHLIST</code> in the backend <code>.env</code> and run the ingest again.
      </Empty>
    ) : (
      <ErrorState error={error} />
    )
  }
  if (isLoading) return <Loading what={symbol.toUpperCase()} />

  const p = data.prices
  const last = p[p.length - 1]
  const prev = p[p.length - 2]
  const change = last && prev ? last.close / prev.close - 1 : null
  // Grants, option exercises and tax withholding are routine; hide them unless asked.
  const tradesWithTicker = allTx ? data.trades : data.trades.filter((t) => t.tx_type !== 'other')
  const hiddenCount = data.trades.length - tradesWithTicker.length

  return (
    <div className="stack">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div className="quote">
          <h1 className="sym">{data.symbol}</h1>
          {data.name && <span className="co">{data.name}</span>}
          {last && (
            <span className="last">
              ${last.close.toFixed(2)}{' '}
              <span className={`ret ${change > 0 ? 'up' : change < 0 ? 'down' : ''}`}>{pct(change, 2)}</span>
            </span>
          )}
        </div>
        <div className="segmented range-picker" role="group" aria-label="Chart range">
          {RANGES.map(([d, l]) => (
            <button key={d} aria-pressed={days === d} onClick={() => setDays(d)}>
              {l}
            </button>
          ))}
        </div>
      </div>

      {p.length ? (
        <section className="panel chart-panel">
          <PriceChart prices={p} events={data.events} trades={data.trades} />
        </section>
      ) : (
        <Empty title="No prices stored yet">Run the prices job to fill the chart.</Empty>
      )}

      <section>
        <h2 style={{ marginBottom: 12 }}>Events</h2>
        {data.events.length ? (
          <div className="tape">
            {data.events.map((e) => (
              <EventRow key={e.id} event={e} showTicker={false} />
            ))}
          </div>
        ) : (
          <p className="note">No filings or news stored for this period.</p>
        )}
      </section>

      <section>
        <div className="section-head">
          <h2>Trades by insiders and Congress</h2>
          {(hiddenCount > 0 || allTx) && (
            <label className="field check">
              <input type="checkbox" checked={allTx} onChange={(e) => setAllTx(e.target.checked)} />
              Include grants, exercises and tax withholding{hiddenCount > 0 ? ` (${hiddenCount})` : ''}
            </label>
          )}
        </div>
        {tradesWithTicker.length ? (
          <TradesTable trades={tradesWithTicker} showTicker={false} />
        ) : (
          <p className="note">No reported trades in this period.</p>
        )}
      </section>
    </div>
  )
}
