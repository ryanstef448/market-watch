import { useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api.js'
import { CHAMBER_LABELS, pct } from '../lib/format.js'
import TradesTable from '../components/TradesTable.jsx'
import { Empty, ErrorState, Loading } from '../components/States.jsx'

function Edge({ stats }) {
  if (!stats)
    return (
      <dd>
        –<small>no trades older than 30 days yet</small>
      </dd>
    )
  return (
    <dd>
      <span className={`ret ${stats.avg_edge > 0 ? 'up' : 'down'}`}>{pct(stats.avg_edge)}</span>
      <small>
        {Math.round(stats.hit_rate * 100)}% right, {stats.n} trades
      </small>
    </dd>
  )
}

export default function Person() {
  const { id } = useParams()
  const { data, error, isLoading } = useQuery({ queryKey: ['person', id], queryFn: () => apiGet(`/people/${id}`) })

  if (error) {
    return error.status === 404 ? <Empty title="Person not found">They may not have any stored trades.</Empty> : <ErrorState error={error} />
  }
  if (isLoading) return <Loading what="profile" />

  const { person, summary, track_record: tr, trades } = data
  const official = person.kind === 'official'
  const role = official
    ? `${CHAMBER_LABELS[person.chamber] || 'Official'}${person.state ? `, ${person.state}` : ''}`
    : trades.find((t) => t.role)?.role || 'Corporate insider'
  const companies = official ? null : [...new Set(trades.map((t) => t.ticker).filter(Boolean))]

  return (
    <div className="stack">
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <h1>{person.name}</h1>
          <p>
            {official && <span className={`chamber ${person.chamber}`}>{CHAMBER_LABELS[person.chamber]}</span>}{' '}
            {official ? role.replace(`${CHAMBER_LABELS[person.chamber]}, `, '') : `${role}${companies?.length ? ` at ${companies.join(', ')}` : ''}`}
          </p>
        </div>
      </div>

      <dl className="facts">
        <div className="fact">
          <dt>Trades reported</dt>
          <dd>
            {summary.trades}
            <small>
              {summary.buys} buys, {summary.sells} sales
            </small>
          </dd>
        </div>
        <div className="fact">
          <dt>Average time to disclose</dt>
          <dd>
            {summary.avg_filing_lag_days === null ? '–' : `${Math.round(summary.avg_filing_lag_days)} days`}
            {official && summary.late_filings > 0 && <small>{summary.late_filings} past 45 days</small>}
          </dd>
        </div>
        <div className="fact">
          <dt>Edge from the trade date</dt>
          <Edge stats={tr.from_trade_date} />
        </div>
        <div className="fact">
          <dt>Edge from disclosure</dt>
          <Edge stats={tr.from_disclosure} />
        </div>
      </dl>
      <p className="note">
        Edge is how the stock did against the S&P 500 in the 30 days after each buy or sale, counted as a
        gain when a bought stock beat the market or a sold one lagged it. The disclosure figure is what
        someone copying these trades from the public filing could have captured.
      </p>

      <section>
        <h2 style={{ marginBottom: 12 }}>All trades</h2>
        <TradesTable trades={trades} showPerson={false} />
      </section>
    </div>
  )
}
