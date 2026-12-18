import { useEffect, useId, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../lib/api.js'

export default function TickerSearch() {
  const [q, setQ] = useState('')
  const [debounced, setDebounced] = useState('')
  const [active, setActive] = useState(0)
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const listId = useId()

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 200)
    return () => clearTimeout(t)
  }, [q])

  const { data = [] } = useQuery({
    queryKey: ['ticker-search', debounced],
    queryFn: () => apiGet('/tickers/search', { q: debounced }),
    enabled: debounced.length > 0,
  })

  function go(symbol) {
    setQ('')
    setOpen(false)
    navigate(`/t/${symbol}`)
  }

  function onKeyDown(e) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => Math.min(a + 1, data.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      if (data[active]) go(data[active].symbol)
      else if (q.trim()) go(q.trim().toUpperCase())
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  const show = open && debounced && data.length > 0
  return (
    <div className="search field">
      <label htmlFor={`${listId}-input`}>Look up a stock</label>
      <input
        id={`${listId}-input`}
        role="combobox"
        aria-expanded={Boolean(show)}
        aria-controls={listId}
        aria-autocomplete="list"
        placeholder="Ticker or company"
        value={q}
        autoComplete="off"
        onChange={(e) => {
          setQ(e.target.value)
          setActive(0)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
      />
      {show && (
        <ul className="search-results" id={listId} role="listbox">
          {data.map((t, i) => (
            <li
              key={t.symbol}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault()
                go(t.symbol)
              }}
              onMouseEnter={() => setActive(i)}
            >
              <span className="sym">{t.symbol}</span>
              <span className="name">{t.name}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
