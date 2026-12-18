import { pct } from '../lib/format.js'

// A diverging bar: zero in the middle, gains grow right (blue), losses grow left (orange).
// `scale` is the move that fills half the track; bigger moves are clipped and marked.
export default function MoveBar({ label, value, scale = 0.1, title }) {
  const has = value !== null && value !== undefined
  const dir = !has || value === 0 ? 'none' : value > 0 ? 'up' : 'down'
  const frac = has ? Math.min(Math.abs(value) / scale, 1) : 0
  const clipped = has && Math.abs(value) > scale
  return (
    <div className="move" title={title}>
      <span className="lbl">{label}</span>
      <span className="track" aria-hidden="true">
        {dir !== 'none' && (
          <span
            className={`bar ${dir}${clipped ? ' clipped' : ''}`}
            style={{ width: `${Math.max(frac * 50, 0.8)}%` }}
          />
        )}
      </span>
      <span className={`val ${dir}`}>
        {has ? pct(value) : <span title="Not enough trading days yet">–</span>}
      </span>
    </div>
  )
}

export function ImpactDots({ impact }) {
  if (impact === null || impact === undefined) return null
  const n = impact >= 3 ? 4 : impact >= 2 ? 3 : impact >= 1 ? 2 : 1
  return (
    <span className="impact" title={`${impact.toFixed(1)}× a typical day's move, after the market`}>
      <span className="impact-dots" aria-hidden="true">
        {[0, 1, 2, 3].map((i) => (
          <i key={i} className={i < n ? 'on' : ''} />
        ))}
      </span>
      {impact.toFixed(1)}×
    </span>
  )
}
