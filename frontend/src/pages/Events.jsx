import { useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api.js'
import { eventLabel } from '../lib/format.js'
import EventRow from '../components/EventRow.jsx'
import { Empty, ErrorState, Loading, Pager } from '../components/States.jsx'

const LIMIT = 30

export default function Events() {
  const [params, setParams] = useSearchParams()
  const ticker = params.get('ticker') || ''
  const type = params.get('type') || ''
  const source = params.get('source') || ''
  const sort = params.get('sort') || 'date'
  const unusual = params.get('unusual') === '1'
  const offset = Number(params.get('offset') || 0)

  function set(key, value) {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'offset') next.delete('offset')
    setParams(next, { replace: true })
  }

  const { data: types = [] } = useQuery({ queryKey: ['event-types'], queryFn: () => apiGet('/events/types') })
  const query = { ticker, type, source, sort, min_impact: unusual ? 2 : undefined, limit: LIMIT, offset }
  const { data, error, isLoading } = useQuery({
    queryKey: ['events', query],
    queryFn: () => apiGet('/events', query),
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Events</h1>
          <p>
            Company filings and news, each with how the stock moved in the next session and over the
            following week.
          </p>
        </div>
        <div className="segmented" role="group" aria-label="Sort events">
          <button aria-pressed={sort === 'date'} onClick={() => set('sort', '')}>
            Latest
          </button>
          <button aria-pressed={sort === 'impact'} onClick={() => set('sort', 'impact')}>
            Most unusual
          </button>
        </div>
      </div>

      <div className="filters">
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
          Kind of event
          <select value={type} onChange={(e) => set('type', e.target.value)}>
            <option value="">All kinds</option>
            {types.map((t) => (
              <option key={t.type} value={t.type}>
                {eventLabel(t.type)} ({t.count})
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Source
          <select value={source} onChange={(e) => set('source', e.target.value)}>
            <option value="">Filings and news</option>
            <option value="8k">SEC 8-K filings</option>
            <option value="news">News</option>
          </select>
        </label>
        <label className="field check">
          <input type="checkbox" checked={unusual} onChange={(e) => set('unusual', e.target.checked ? '1' : '')} />
          Only moves over 2× a typical day
        </label>
      </div>

      {error ? (
        <ErrorState error={error} />
      ) : isLoading ? (
        <Loading what="events" />
      ) : data.total === 0 ? (
        ticker || type || source || unusual ? (
          <Empty title="No events match these filters">Clear a filter or pick another ticker.</Empty>
        ) : (
          <Empty title="No events yet">
            Load data with <code>python -m app.ingest.cli backfill</code> from the backend folder.
          </Empty>
        )
      ) : (
        <>
          <section className="tape" aria-label="Events">
            <div className="tape-head" aria-hidden="true">
              <span>Date</span>
              <span>Event</span>
              <span className="axis">
                <span>Fell</span>
                <span>Stock move</span>
                <span>Rose</span>
              </span>
            </div>
            {data.items.map((e) => (
              <EventRow key={e.id} event={e} />
            ))}
          </section>
          <Pager total={data.total} offset={offset} limit={LIMIT} onChange={(o) => set('offset', String(o))} />
        </>
      )}
    </>
  )
}
