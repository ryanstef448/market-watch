import { Link } from 'react-router-dom'
import { amountRange, businessDaysBetween, CHAMBER_LABELS, pct, shortDate } from '../lib/format.js'

const TX_LABEL = { buy: 'Buy', sell: 'Sell', exchange: 'Exchange', other: 'Other' }
const FORM4_CODES = {
  A: 'Grant or award',
  M: 'Option exercise',
  F: 'Shares withheld for tax',
  G: 'Gift',
  C: 'Conversion',
  D: 'Returned to company',
  J: 'Other acquisition or disposal',
  W: 'Inheritance',
}

// Congress: 45 calendar days to disclose. Form 4: 2 business days.
const LAG_RULES = {
  congress: { limit: 45, max: 90, unit: 'd', words: 'days' },
  corp: { limit: 2, max: 8, unit: 'bd', words: 'business days' },
}

export function LagBar({ trade }) {
  const corp = trade.chamber === 'corp'
  const rule = LAG_RULES[corp ? 'corp' : 'congress']
  const days = corp ? businessDaysBetween(trade.tx_date, trade.filed_date) : trade.filing_lag_days
  if (days === null || days === undefined) return <span className="cell-sub">–</span>
  const late = days > rule.limit
  const title = `Disclosed ${days} ${rule.words} after the trade${late ? `, past the ${rule.limit}-${rule.words.replace(/s$/, '')} limit` : ''}`
  return (
    <span className="lag" title={title}>
      <span className="track" aria-hidden="true">
        <span className={`fill${late ? ' late' : ''}`} style={{ width: `${Math.min(days / rule.max, 1) * 100}%` }} />
        <span className="limit" style={{ left: `${(rule.limit / rule.max) * 100}%` }} />
      </span>
      <span className={`days${late ? ' late' : ''}`}>
        {days}
        {rule.unit}
      </span>
    </span>
  )
}

function Ret({ value }) {
  if (value === null || value === undefined) return <span className="cell-sub">–</span>
  return <span className={`ret ${value > 0 ? 'up' : value < 0 ? 'down' : ''}`}>{pct(value)}</span>
}

export default function TradesTable({ trades, showPerson = true, showTicker = true }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {showPerson && <th scope="col">Who</th>}
            <th scope="col">Trade</th>
            <th scope="col">Traded</th>
            <th scope="col" className="num">Value</th>
            <th scope="col" className="num" title="Days from the trade to its public disclosure">
              Disclosed after
            </th>
            <th scope="col" className="num" title="Stock minus S&P 500 over the 30 days after the trade">
              30 days later
            </th>
          </tr>
        </thead>
        <tbody>
          {trades.map((t) => (
            <tr key={t.id}>
              {showPerson && (
                <td>
                  {t.person ? (
                    <Link className="person-link" to={`/p/${t.person.id}`}>
                      {t.person.name}
                    </Link>
                  ) : (
                    '–'
                  )}
                  <span className="cell-sub">
                    {t.chamber === 'corp' ? (
                      t.role || 'Insider'
                    ) : (
                      <>
                        <span className={`chamber ${t.chamber}`}>{CHAMBER_LABELS[t.chamber]}</span>{' '}
                        {t.role && t.role !== 'Self' ? t.role : ''}
                      </>
                    )}
                  </span>
                </td>
              )}
              <td className="asset">
                <span className={`tx ${t.tx_type}`}>{TX_LABEL[t.tx_type] || t.tx_type}</span>{' '}
                {showTicker && t.ticker ? (
                  <Link className="ticker-link" to={`/t/${t.ticker}`}>
                    {t.ticker}
                  </Link>
                ) : null}
                <span className="cell-sub">
                  {t.chamber === 'corp' && t.tx_type === 'other'
                    ? FORM4_CODES[t.tx_code] || `Form 4 code ${t.tx_code}`
                    : t.asset_name}
                  {t.chamber === 'corp' && t.shares
                    ? `, ${Math.round(t.shares).toLocaleString()} sh${t.price ? ` at $${t.price.toFixed(2)}` : ''}`
                    : ''}
                </span>
              </td>
              <td className="date-cell">
                {shortDate(t.tx_date, { year: true })}
                {t.source_url && (
                  <a className="cell-sub" href={t.source_url} target="_blank" rel="noreferrer">
                    Source filing
                  </a>
                )}
              </td>
              <td className="num">{amountRange(t.amount_low, t.amount_high)}</td>
              <td className="num">
                <LagBar trade={t} />
              </td>
              <td className="num">
                <Ret value={t.abn_tx_30} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
