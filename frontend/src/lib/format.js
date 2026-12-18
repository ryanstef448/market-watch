// Formatting helpers. Returns are decimal fractions (0.031 = +3.1%).

export function pct(v, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(v)) return '–'
  const s = (v * 100).toFixed(digits)
  return `${v > 0 ? '+' : ''}${s}%`
}

export function money(v) {
  if (v === null || v === undefined) return '–'
  const abs = Math.abs(v)
  if (abs >= 1e9) return `$${(v / 1e9).toFixed(1)}B`
  if (abs >= 1e6) return `$${(v / 1e6).toFixed(1)}M`
  if (abs >= 1e3) return `$${Math.round(v / 1e3)}K`
  return `$${Math.round(v)}`
}

// Congress reports ranges ("$1,001 - $15,000"); insiders report exact values.
export function amountRange(low, high) {
  if (low === null || low === undefined) return '–'
  if (high === null || high === undefined) return `Over ${money(low)}`
  if (Math.abs(high - low) < 1) return money(low)
  return `${money(low)}–${money(high)}`
}

// Dates arrive as "YYYY-MM-DD" (calendar dates) or "YYYY-MM-DDTHH:MM:SS" (US/Eastern, no zone).
// Parse the parts directly so the browser's time zone never shifts the day.
function parts(iso) {
  const [d, t] = iso.split('T')
  const [y, m, day] = d.split('-').map(Number)
  const [hh = 0, mm = 0] = (t || '').split(':').map(Number)
  return { y, m, day, hh, mm, hasTime: Boolean(t) }
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export function shortDate(iso, { year = false } = {}) {
  if (!iso) return '–'
  const p = parts(iso)
  return `${MONTHS[p.m - 1]} ${p.day}${year ? `, ${p.y}` : ''}`
}

export function timeET(iso) {
  if (!iso) return ''
  const p = parts(iso)
  if (!p.hasTime || (p.hh === 0 && p.mm === 0)) return ''
  const h12 = ((p.hh + 11) % 12) + 1
  return `${h12}:${String(p.mm).padStart(2, '0')} ${p.hh < 12 ? 'am' : 'pm'} ET`
}

export function dateOnly(iso) {
  return iso ? iso.slice(0, 10) : null
}

// Weekdays after `from` up to and including `to` (exchange holidays are not excluded).
export function businessDaysBetween(from, to) {
  if (!from || !to) return null
  const a = new Date(`${from}T12:00:00Z`)
  const b = new Date(`${to}T12:00:00Z`)
  let n = 0
  for (let d = new Date(a); d < b; ) {
    d.setUTCDate(d.getUTCDate() + 1)
    const wd = d.getUTCDay()
    if (wd !== 0 && wd !== 6) n += 1
  }
  return n
}

export const EVENT_LABELS = {
  earnings: 'Earnings',
  exec_change: 'Leadership change',
  material_agreement: 'Material agreement',
  agreement_terminated: 'Agreement ended',
  acquisition: 'Acquisition or sale',
  restructuring: 'Restructuring',
  impairment: 'Impairment',
  bankruptcy: 'Bankruptcy',
  restatement: 'Restatement',
  delisting: 'Listing notice',
  auditor_change: 'Auditor change',
  shareholder_vote: 'Shareholder vote',
  debt: 'New debt',
  equity_sale: 'Equity sale',
  bylaws: 'Bylaw change',
  reg_fd: 'Disclosure',
  other_event: 'Other filing',
  company: 'Company news',
}

export function eventLabel(type) {
  return EVENT_LABELS[type] || (type ? type[0].toUpperCase() + type.slice(1) : 'Event')
}

export const CHAMBER_LABELS = { corp: 'Corporate insider', house: 'House', senate: 'Senate', exec: 'Executive branch' }
