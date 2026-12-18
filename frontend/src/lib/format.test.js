import { describe, expect, it } from 'vitest'
import { amountRange, money, pct, shortDate, timeET } from './format.js'
import { buildMarkers, snapToSession } from '../components/PriceChart.jsx'

describe('format', () => {
  it('formats signed percentages', () => {
    expect(pct(0.0312)).toBe('+3.1%')
    expect(pct(-0.004, 2)).toBe('-0.40%')
    expect(pct(null)).toBe('–')
  })

  it('formats money and congressional ranges', () => {
    expect(money(2_400_000)).toBe('$2.4M')
    expect(money(15_000)).toBe('$15K')
    expect(amountRange(1001, 15000)).toBe('$1K–$15K')
    expect(amountRange(50_000_000, null)).toBe('Over $50.0M')
    expect(amountRange(25500, 25500)).toBe('$26K')
  })

  it('never shifts calendar dates with the browser time zone', () => {
    expect(shortDate('2026-01-01')).toBe('Jan 1')
    expect(shortDate('2026-11-17T21:20:51')).toBe('Nov 17')
    expect(timeET('2026-11-17T16:20:51')).toBe('4:20 pm ET')
    expect(timeET('2026-11-17T00:00:00')).toBe('')
  })
})

describe('chart markers', () => {
  const prices = ['2026-03-05', '2026-03-06', '2026-03-09'].map((date) => ({ date, close: 1 }))

  it('moves weekend dates to the next session', () => {
    expect(snapToSession('2026-03-07', prices.map((p) => p.date))).toBe('2026-03-09')
    expect(snapToSession('2026-03-10', prices.map((p) => p.date))).toBeNull()
  })

  it('builds sorted markers and skips non-market trades', () => {
    const markers = buildMarkers(
      prices,
      [{ occurred_at: '2026-03-07T10:00:00', source: '8k', impact: 3 }],
      [
        { tx_type: 'buy', tx_date: '2026-03-05', chamber: 'corp' },
        { tx_type: 'sell', tx_date: '2026-03-06', chamber: 'house' },
        { tx_type: 'other', tx_date: '2026-03-06', chamber: 'corp' },
      ],
    )
    expect(markers.map((m) => [m.time, m.shape, m.text ?? ''])).toEqual([
      ['2026-03-05', 'arrowUp', ''],
      ['2026-03-06', 'arrowDown', 'H'],
      ['2026-03-09', 'circle', ''],
    ])
  })

  it('combines same-day trades of one kind into a single counted marker', () => {
    const sale = { tx_type: 'sell', tx_date: '2026-03-06', chamber: 'corp' }
    const houseBuy = { tx_type: 'buy', tx_date: '2026-03-06', chamber: 'house' }
    const markers = buildMarkers(prices, [], [sale, sale, sale, houseBuy, houseBuy])
    expect(markers.map((m) => [m.shape, m.text ?? ''])).toEqual([
      ['arrowDown', '3'],
      ['arrowUp', 'H×2'],
    ])
  })
})

describe('business days', () => {
  it('skips weekends', async () => {
    const { businessDaysBetween } = await import('./format.js')
    expect(businessDaysBetween('2026-03-05', '2026-03-09')).toBe(2) // Thu -> Mon
    expect(businessDaysBetween('2026-03-06', '2026-03-06')).toBe(0)
    expect(businessDaysBetween(null, '2026-03-06')).toBeNull()
  })
})
