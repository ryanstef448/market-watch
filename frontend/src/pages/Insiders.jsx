import { Link, useParams, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api.js'
import { money, shortDate } from '../lib/format.js'
import TradesTable from '../components/TradesTable.jsx'
import { Empty, ErrorState, Loading, Pager } from '../components/States.jsx'

const LIMIT = 50

const COPY = {
  corporate: {
    title: 'Insider trades',
    intro:
      'Officers, directors and 10% owners must report trades in their own company on SEC Form 4 within two business days.',
  },
  congress: {
    title: 'Congress trades',
    intro:
      'Members of Congress report stock trades on Periodic Transaction Reports within 45 days. They give a dollar range, not an exact amount.',
  },
}

function Clusters({ clusters, who }) {
  return (
    <section className="panel">
      <h2>Buying together</h2>
      <p className="sub">Three or more {who} buying the same stock within two weeks, in the last 90 days.</p>
      {clusters.length === 0 ? (
        <p className="note">None in this period.</p>
      ) : (
        <ul className="signal-list">
          {clusters.map((c) => (
            <li key={`${c.ticker}-${c.start}`}>
              <div className="top">
                <Link className="ticker-link" to={`/t/${c.ticker}`}>
                  {c.ticker}
                </Link>
                <span>
                  {c.people} buyers, {money(c.total_value)}
                </span>
              </div>
              <div className="names">
                {shortDate(c.start)} to {shortDate(c.end)}: {c.names.slice(0, 4).join(', ')}
                {c.names.length > 4 ? ` and ${c.names.length - 4} more` : ''}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function TopTickers({ rows }) {
  if (!rows?.length) return null
  const max = Math.max(...rows.map((r) => r.trades))
  return (
    <section className="panel">
      <h2>Most traded by Congress</h2>
      <p className="sub">Stocks with the most reported trades in the last 90 days.</p>
      <ul className="bar-list">
        {rows.map((r) => (
          <li key={r.ticker}>
            <Link className="ticker-link" to={`/t/${r.ticker}`}>
              {r.ticker}
            </Link>
            <span className="fill" style={{ width: `${(r.trades / max) * 100}%` }} aria-hidden="true" />
            <span className="n">
              {r.trades} by {r.members}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Unparsed() {
  const { data = [] } = useQuery({ queryKey: ['unparsed'], queryFn: () => apiGet('/insiders/unparsed', { limit: 8 }) })
  if (!data.length) return null
  return (
    <section className="panel">
      <h2>Filings we couldn't read</h2>
      <p className="sub">Paper reports are scanned images with no text. Open them on the official site.</p>
      <ul className="signal-list">
        {data.map((u) => (
          <li key={u.url}>
            <div className="top">
              <a href={u.url} target="_blank" rel="noreferrer">
                {u.person_name}
              </a>
              <span>{shortDate(u.filed_date)}</span>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Insiders() {
  const { group = 'corporate' } = useParams()
  const isCongress = group === 'congress'
  const [params, setParams] = useSearchParams()
  const tx = params.get('tx') || 'market'
  const ticker = params.get('ticker') || ''
  const chamber = params.get('chamber') || (isCongress ? 'congress' : 'corp')
  const minAmount = params.get('min') || ''
  const offset = Number(params.get('offset') || 0)

  function set(key, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'offset') next.delete('offset')
    setParams(next, { replace: true })
  }

  const query = {
    chamber: isCongress ? chamber : 'corp',
    tx_type: tx === 'all' ? undefined : tx,
    ticker,
    min_amount: minAmount,
    limit: LIMIT,
    offset,
  }
  const { data, error, isLoading } = useQuery({
    queryKey: ['trades', query],
    queryFn: () => apiGet('/insiders', query),
    placeholderData: keepPreviousData,
  })
  const { data: signals } = useQuery({ queryKey: ['signals'], queryFn: () => apiGet('/insiders/signals') })
  const copy = COPY[isCongress ? 'congress' : 'corporate']

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{copy.title}</h1>
          <p>{copy.intro}</p>
        </div>
      </div>

      <div className="filters">
        <div className="field">
          Trades
          <div className="segmented" role="group" aria-label="Trade type">
            {[
              ['market', 'Buys and sales'],
              ['buy', 'Buys'],
              ['sell', 'Sales'],
              ['all', 'Everything'],
            ].map(([v, l]) => (
              <button key={v} aria-pressed={tx === v} onClick={() => set('tx', v === 'market' ? '' : v)}>
                {l}
              </button>
            ))}
          </div>
        </div>
        {isCongress && (
          <label className="field">
            Chamber
            <select value={chamber} onChange={(e) => set('chamber', e.target.value === 'congress' ? '' : e.target.value)}>
              <option value="congress">House and Senate</option>
              <option value="house">House</option>
              <option value="senate">Senate</option>
            </select>
          </label>
        )}
        <label className="field">
          Ticker
          <input
            value={ticker}
            placeholder="Any"
            onChange={(e) => set('ticker', e.target.value.toUpperCase().trim())}
            style={{ width: 110, minWidth: 0 }}
          />
        </label>
        <label className="field">
          Size
          <select value={minAmount} onChange={(e) => set('min', e.target.value)}>
            <option value="">Any amount</option>
            <option value="15000">$15K or more</option>
            <option value="100000">$100K or more</option>
            <option value="1000000">$1M or more</option>
          </select>
        </label>
      </div>

      <div className="split">
        <div>
          {error ? (
            <ErrorState error={error} />
          ) : isLoading ? (
            <Loading what="trades" />
          ) : data.total === 0 ? (
            <Empty title="No trades match these filters">
              {isCongress
                ? 'Try another chamber or ticker. Senate data is only loaded after its terms of use are accepted in the backend settings.'
                : 'Try another ticker, or include grants and other non-market transactions with "Everything".'}
            </Empty>
          ) : (
            <>
              <TradesTable trades={data.items} />
              <Pager total={data.total} offset={offset} limit={LIMIT} onChange={(o) => set('offset', String(o))} />
            </>
          )}
        </div>
        <aside>
          {signals && (
            <>
              {isCongress && <TopTickers rows={signals.congress_top_tickers} />}
              <Clusters
                clusters={signals[isCongress ? 'congress' : 'corp'].clusters}
                who={isCongress ? 'members' : 'insiders'}
              />
            </>
          )}
          {isCongress && <Unparsed />}
        </aside>
      </div>
    </>
  )
}
