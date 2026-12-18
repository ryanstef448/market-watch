import { NavLink, Route, Routes } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from './lib/api.js'
import { shortDate } from './lib/format.js'
import TickerSearch from './components/TickerSearch.jsx'
import Events from './pages/Events.jsx'
import Insiders from './pages/Insiders.jsx'
import Ticker from './pages/Ticker.jsx'
import Person from './pages/Person.jsx'
import { Empty } from './components/States.jsx'

function DataStatus() {
  const { data } = useQuery({ queryKey: ['status'], queryFn: () => apiGet('/status'), staleTime: 300_000 })
  if (!data) return null
  return (
    <p>
      Prices through {data.last_price_date ? shortDate(data.last_price_date, { year: true }) : 'n/a'}.
      <br />
      {data.counts.events.toLocaleString()} events, {data.counts.trades.toLocaleString()} trades.
    </p>
  )
}

export default function App() {
  return (
    <div className="shell">
      <header className="rail">
        <NavLink to="/" className="brand">
          Market Watch
          <small>Who moved the market, and who traded it</small>
        </NavLink>
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end>
            Events
          </NavLink>
          <NavLink to="/insiders/corporate">Insider trades</NavLink>
          <NavLink to="/insiders/congress">Congress trades</NavLink>
        </nav>
        <TickerSearch />
        <div className="rail-foot">
          <DataStatus />
        </div>
      </header>
      <main className="main">
        <Routes>
          <Route path="/" element={<Events />} />
          <Route path="/insiders/:group" element={<Insiders />} />
          <Route path="/t/:symbol" element={<Ticker />} />
          <Route path="/p/:id" element={<Person />} />
          <Route
            path="*"
            element={
              <Empty title="Page not found">
                Use the navigation on the left, or look up a stock by its ticker.
              </Empty>
            }
          />
        </Routes>
      </main>
    </div>
  )
}
