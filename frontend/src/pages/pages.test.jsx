import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../App.jsx'

const EVENT = {
  id: 1, ticker: 'NVDA', company: 'NVIDIA CORP', source: '8k', type: 'earnings',
  headline: 'NVIDIA: Results of operations (earnings)', summary: null, url: 'https://sec.gov/x',
  occurred_at: '2026-11-17T16:20:51', ret_pre: 0.01, ret_d1: -0.0289, ret_d5: 0.04,
  abn_d1: -0.0259, abn_d5: 0.03, impact: 2.4,
}
const TRADE = {
  id: 7, ticker: 'NVDA', asset_name: 'NVIDIA Corporation (NVDA)', chamber: 'house', role: 'Spouse',
  tx_type: 'buy', tx_code: 'P', tx_date: '2026-10-01', filed_date: '2026-11-20', filing_lag_days: 50,
  shares: null, price: null, amount_low: 15001, amount_high: 50000, value: 32500.5,
  source_url: 'https://house.gov/x.pdf', parse_status: 'ok', abn_tx_30: 0.051, abn_filed_30: -0.01,
  person: { id: 3, name: 'Pat Example', kind: 'official', chamber: 'house', party: null, state: 'CA' },
}

function mockApi(routes) {
  const calls = []
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
    calls.push(url)
    const path = url.split('?')[0]
    const body = routes[path]
    if (body === undefined) return new Response('{"detail":"not found"}', { status: 404 })
    return new Response(JSON.stringify(typeof body === 'function' ? body(url) : body), { status: 200 })
  })
  return calls
}

function renderAt(path) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const STATUS = { counts: { events: 1, trades: 1, tickers_with_prices: 2 }, last_price_date: '2026-12-11', runs: [] }

describe('Events page', () => {
  it('lists events with their price moves and filters by sort', async () => {
    const calls = mockApi({
      '/api/status': STATUS,
      '/api/events/types': [{ type: 'earnings', count: 1 }],
      '/api/events': { total: 1, items: [EVENT] },
    })
    renderAt('/')
    const row = (await screen.findByText(EVENT.headline)).closest('article')
    expect(within(row).getByText('-2.9%')).toBeInTheDocument()
    expect(within(row).getByText('+4.0%')).toBeInTheDocument()
    expect(within(row).getByText('Earnings (8-K filing)')).toBeInTheDocument()
    expect(within(row).getByText('-2.6% vs market')).toBeInTheDocument()
    expect(within(row).getByText('2.4×')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Most unusual' }))
    expect(calls.some((u) => u.startsWith('/api/events?') && u.includes('sort=impact'))).toBe(true)
  })

  it('explains how to load data when the database is empty', async () => {
    mockApi({ '/api/status': STATUS, '/api/events/types': [], '/api/events': { total: 0, items: [] } })
    renderAt('/')
    expect(await screen.findByText('No events yet')).toBeInTheDocument()
  })

  it('shows a clear error when the API is down', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'))
    renderAt('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('Start the backend on port 8000')
  })
})

describe('Congress page', () => {
  it('shows trades with the disclosure lag past the 45-day limit', async () => {
    const calls = mockApi({
      '/api/status': STATUS,
      '/api/insiders': { total: 1, items: [TRADE] },
      '/api/insiders/signals': {
        corp: { clusters: [], large_buys: [] },
        congress: { clusters: [], large_buys: [] },
        congress_top_tickers: [{ ticker: 'NVDA', trades: 4, members: 3 }],
      },
      '/api/insiders/unparsed': [],
    })
    renderAt('/insiders/congress')
    expect(await screen.findByRole('link', { name: 'Pat Example' })).toHaveAttribute('href', '/p/3')
    expect(screen.getByText('$15K–$50K')).toBeInTheDocument()
    expect(screen.getByText('50d')).toHaveClass('late')
    expect(screen.getByText('+5.1%')).toBeInTheDocument()
    expect(screen.getByText('Most traded by Congress')).toBeInTheDocument()
    expect(calls.some((u) => u.includes('chamber=congress') && u.includes('tx_type=market'))).toBe(true)

    await userEvent.click(screen.getByRole('button', { name: 'Buys' }))
    expect(calls.some((u) => u.includes('tx_type=buy'))).toBe(true)
  })
})

describe('Ticker page', () => {
  it('renders the quote, events and trades', async () => {
    mockApi({
      '/api/status': STATUS,
      '/api/tickers/NVDA': {
        symbol: 'NVDA', name: 'NVIDIA CORP',
        prices: [
          { date: '2026-11-16', open: 1, high: 1, low: 1, close: 100 },
          { date: '2026-11-17', open: 1, high: 1, low: 1, close: 102 },
        ],
        events: [EVENT], trades: [TRADE],
      },
    })
    renderAt('/t/NVDA')
    expect(await screen.findByRole('heading', { name: 'NVDA' })).toBeInTheDocument()
    expect(screen.getByText('+2.00%')).toBeInTheDocument()
    expect(screen.getByText(EVENT.headline)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Pat Example' })).toBeInTheDocument()
  })

  it('explains how to add a ticker with no data', async () => {
    mockApi({ '/api/status': STATUS })
    renderAt('/t/ZZZZ')
    expect(await screen.findByText('No data for ZZZZ')).toBeInTheDocument()
  })
})
