import '@testing-library/jest-dom/vitest'
import { afterEach, vi } from 'vitest'
import { cleanup } from '@testing-library/react'

// jsdom has no canvas; the chart library is replaced with a stub in tests.
vi.mock('lightweight-charts', () => {
  const series = { setData: vi.fn() }
  return {
    CandlestickSeries: {},
    createChart: vi.fn(() => ({
      addSeries: vi.fn(() => series),
      timeScale: () => ({ fitContent: vi.fn() }),
      remove: vi.fn(),
    })),
    createSeriesMarkers: vi.fn(),
  }
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})
