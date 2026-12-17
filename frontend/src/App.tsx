import { useRef, useState } from 'react'
import { useAppStore } from './store/useAppStore'

const STAGES = [
  { label: 'Stage 1', title: 'CSV ingest + constraints', status: 'Ready' },
  { label: 'Stage 2', title: 'Optimisation engine', status: 'Day 2' },
  { label: 'Stage 3', title: '3D planner + manual edits', status: 'Day 3' },
  { label: 'Stage 4', title: 'RSVP re-optimisation', status: 'Day 3' },
  { label: 'Stage 5', title: 'AWS + demo', status: 'Day 4' },
]

export default function App() {
  const inputRef = useRef<HTMLInputElement>(null)
  const [error, setError] = useState<string | null>(null)
  const { fileName, csvText, rowCount, setUpload, reset } = useAppStore()

  async function handleFile(file: File | undefined) {
    setError(null)
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setError('Please upload a .csv file.')
      return
    }
    try {
      const text = await file.text()
      setUpload(file.name, text)
    } catch {
      setError('Could not read that file. Please try again.')
    }
  }

  const previewLines = csvText ? csvText.split(/\r?\n/).filter(Boolean).slice(0, 6) : []

  return (
    <main className="min-h-screen bg-cream px-6 py-10">
      <div className="mx-auto max-w-6xl space-y-8">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-[0.2em] text-rose">Winter wedding seating intelligence</p>
            <h1 className="mt-2 text-4xl font-bold tracking-tight text-ink">ShaadiSense 3D</h1>
            <p className="mt-2 max-w-2xl text-slate-600">
              From guest spreadsheet to a validated, winter-aware seating plan. Day 1 scaffold is ready:
              CSV ingestion, venue template, and the shared constraint engine are in place.
            </p>
          </div>
          <span className="badge">Hackathon build · Day 1</span>
        </header>

        <section className="grid gap-6 lg:grid-cols-3">
          <div className="card lg:col-span-2">
            <div className="flex items-center justify-between gap-4">
              <div>
                <h2 className="text-xl font-semibold">1. Upload guest CSV</h2>
                <p className="mt-1 text-sm text-slate-600">
                  The backend will validate columns, RSVP values, guardian references and duplicates before processing.
                </p>
              </div>
              {fileName && (
                <button
                  className="rounded-lg border border-rose/30 px-3 py-1.5 text-sm font-medium text-rose hover:bg-cream"
                  onClick={() => {
                    reset()
                    if (inputRef.current) inputRef.current.value = ''
                  }}
                >
                  Clear
                </button>
              )}
            </div>

            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="mt-6 flex w-full flex-col items-center justify-center rounded-xl border-2 border-dashed border-rose/30 bg-cream/60 px-4 py-10 text-center transition hover:border-rose/60"
            >
              <span className="text-3xl" aria-hidden="true">📄</span>
              <span className="mt-2 font-semibold text-ink">
                {fileName ?? 'Choose a guest CSV file'}
              </span>
              <span className="mt-1 text-sm text-slate-500">
                {rowCount > 0 ? `${rowCount - 1} data rows detected` : 'CSV preview appears here'}
              </span>
            </button>

            <input
              ref={inputRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(event) => void handleFile(event.target.files?.[0])}
            />

            {error && <p className="mt-3 text-sm font-medium text-red-600">{error}</p>}

            {previewLines.length > 0 && (
              <pre className="mt-5 max-h-56 overflow-auto rounded-xl bg-ink p-4 text-xs leading-relaxed text-emerald-100">
                {previewLines.join('\n')}
              </pre>
            )}
          </div>

          <aside className="card">
            <h2 className="text-xl font-semibold">Build status</h2>
            <ol className="mt-4 space-y-3">
              {STAGES.map((stage) => (
                <li key={stage.label} className="flex items-start gap-3">
                  <span className="mt-0.5 h-2.5 w-2.5 shrink-0 rounded-full bg-emerald" />
                  <div>
                    <p className="text-xs font-semibold uppercase tracking-wide text-rose">{stage.label}</p>
                    <p className="text-sm font-medium text-ink">{stage.title}</p>
                    <p className="text-xs text-slate-500">{stage.status}</p>
                  </div>
                </li>
              ))}
            </ol>
          </aside>
        </section>

        <section className="card">
          <h2 className="text-xl font-semibold">Fixed winter venue</h2>
          <p className="mt-2 text-sm text-slate-600">
            <strong>40 tables</strong> · 408 total seats · 150 accessible seats · 4 near-door tables.
            Higher warmth scores mark tables closer to heaters and away from draughts.
          </p>
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            <span className="badge">Warm tables T28, T29, T36, T37</span>
            <span className="badge">Accessible aisles</span>
            <span className="badge">Near door T01, T02, T09, T10</span>
          </div>
        </section>
      </div>
    </main>
  )
}
