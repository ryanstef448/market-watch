import { useEffect, useRef } from 'react'
import { CandlestickSeries, createChart, createSeriesMarkers } from 'lightweight-charts'
import { dateOnly } from '../lib/format.js'

const C = {
  ink: '#14213d',
  muted: '#6b7689',
  line: '#e6eaef',
  gain: '#2459c9',
  loss: '#c2501b',
  house: '#2e7d6b',
  senate: '#6a4c93',
}

// Markers have to sit on a trading day that exists in the price data, so dates that fall on
// weekends or holidays move to the next session (when the market could first react).
export function snapToSession(day, sessions) {
  for (const s of sessions) if (s >= day) return s
  return null
}

// One marker per session and kind: several insider sales on one day become a single arrow with
// a count, so busy days don't stack into a tower of markers.
export function buildMarkers(prices, events, trades) {
  const sessions = prices.map((p) => p.date)
  const groups = new Map()
  function add(time, kind, base, weight = 0) {
    const key = `${time}|${kind}`
    const g = groups.get(key) || { ...base, time, n: 0, weight: 0 }
    g.n += 1
    g.weight = Math.max(g.weight, weight)
    groups.set(key, g)
  }
  for (const e of events) {
    const t = snapToSession(dateOnly(e.occurred_at), sessions)
    if (!t) continue
    const is8k = e.source === '8k'
    add(t, is8k ? '8k' : 'news', { position: 'aboveBar', shape: 'circle', color: is8k ? C.ink : C.muted, prefix: '' }, e.impact || 0)
  }
  for (const tr of trades) {
    if (tr.tx_type !== 'buy' && tr.tx_type !== 'sell') continue
    const t = snapToSession(tr.tx_date, sessions)
    if (!t) continue
    const buy = tr.tx_type === 'buy'
    const color = tr.chamber === 'house' ? C.house : tr.chamber === 'senate' ? C.senate : buy ? C.gain : C.loss
    const prefix = tr.chamber === 'house' ? 'H' : tr.chamber === 'senate' ? 'S' : ''
    add(t, `${tr.chamber}-${tr.tx_type}`, {
      position: buy ? 'belowBar' : 'aboveBar',
      shape: buy ? 'arrowUp' : 'arrowDown',
      color,
      prefix,
    })
  }
  return [...groups.values()]
    .map(({ n, weight, prefix, ...m }) => {
      const count = n > 1 ? String(n) : ''
      const text = prefix && count ? `${prefix}×${count}` : prefix || count
      return { ...m, ...(text ? { text } : {}), ...(m.shape === 'circle' ? { size: weight >= 2 ? 1.4 : 0.8 } : {}) }
    })
    .sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0))
}

export default function PriceChart({ prices, events, trades }) {
  const ref = useRef(null)

  useEffect(() => {
    if (!ref.current || !prices.length) return undefined
    const chart = createChart(ref.current, {
      autoSize: true,
      layout: {
        background: { color: '#ffffff' },
        textColor: C.muted,
        fontFamily: "'Public Sans Variable', system-ui, sans-serif",
        fontSize: 12,
        attributionLogo: true,
      },
      grid: { vertLines: { visible: false }, horzLines: { color: C.line } },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false },
      crosshair: { vertLine: { color: C.muted }, horzLine: { color: C.muted } },
    })
    const series = chart.addSeries(CandlestickSeries, {
      upColor: C.gain,
      downColor: C.loss,
      borderVisible: false,
      wickUpColor: C.gain,
      wickDownColor: C.loss,
    })
    series.setData(
      prices.map((p) => ({
        time: p.date,
        open: p.open ?? p.close,
        high: p.high ?? p.close,
        low: p.low ?? p.close,
        close: p.close,
      })),
    )
    createSeriesMarkers(series, buildMarkers(prices, events, trades))
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [prices, events, trades])

  return (
    <>
      <div className="chart" ref={ref} role="img" aria-label="Daily price chart with company events and trades marked" />
      <div className="legend">
        <span>
          <i className="dot" style={{ background: C.ink }} /> 8-K filing
        </span>
        <span>
          <i className="dot" style={{ background: C.muted }} /> News
        </span>
        <span>
          <i style={{ background: C.gain }} /> Insider buy
        </span>
        <span>
          <i style={{ background: C.loss }} /> Insider sale
        </span>
        <span>
          <i style={{ background: C.house }} /> House trade (H)
        </span>
        <span>
          <i style={{ background: C.senate }} /> Senate trade (S)
        </span>
      </div>
    </>
  )
}
