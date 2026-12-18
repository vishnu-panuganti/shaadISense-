import { useRef } from 'react'
import type { UploadResponse } from '../types'

interface UploadPanelProps {
  fileName: string | null
  preview: UploadResponse | null
  busy: boolean
  onFile: (file: File) => void
  onSample: () => void
  onGenerate: () => void
  onClear: () => void
}

export default function UploadPanel({
  fileName,
  preview,
  busy,
  onFile,
  onSample,
  onGenerate,
  onClear,
}: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const stats = preview?.stats ?? {}
  const errors = preview?.issues.filter((issue) => issue.severity === 'error') ?? []
  const warnings = preview?.issues.filter((issue) => issue.severity === 'warning') ?? []

  return (
    <section className="card">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold">1. Upload guest CSV</h2>
          <p className="mt-1 text-sm text-slate-600">
            The same backend validation used by the optimiser checks columns, RSVP values,
            guardians and duplicates.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn" type="button" onClick={onSample} disabled={busy}>
            Use sample dataset
          </button>
          {fileName && (
            <button className="btn btn-ghost" type="button" onClick={onClear}>
              Clear
            </button>
          )}
        </div>
      </div>

      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        className="mt-6 flex w-full flex-col items-center justify-center rounded-xl border-2 border-dashed border-rose/30 bg-cream/60 px-4 py-8 text-center transition hover:border-rose/60"
      >
        <span className="text-3xl" aria-hidden="true">📄</span>
        <span className="mt-2 font-semibold text-ink">{fileName ?? 'Choose a guest CSV file'}</span>
        <span className="mt-1 text-sm text-slate-500">
          {preview ? `${stats.rows_seen ?? 0} rows parsed` : 'CSV preview appears here'}
        </span>
      </button>

      <input
        ref={inputRef}
        type="file"
        accept=".csv,text/csv"
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) onFile(file)
          event.target.value = ''
        }}
      />

      {preview && (
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-rose/10 bg-white p-4">
            <h3 className="text-sm font-semibold text-ink">Validation preview</h3>
            <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
              <span>Confirmed</span>
              <strong>{stats.confirmed ?? 0}</strong>
              <span>Pending</span>
              <strong>{stats.pending ?? 0}</strong>
              <span>Declined</span>
              <strong>{stats.declined ?? 0}</strong>
              <span>Accessibility</span>
              <strong>{stats.accessibility_required ?? 0}</strong>
            </div>
            <p
              className={`mt-3 text-sm font-semibold ${preview.ok ? 'text-emerald' : 'text-red-600'}`}
            >
              {preview.ok
                ? 'No blocking errors found.'
                : `${errors.length} error(s) must be fixed before planning.`}
            </p>
          </div>
          <div className="rounded-xl border border-rose/10 bg-white p-4">
            <h3 className="text-sm font-semibold text-ink">
              Issues <span className="text-xs text-slate-400">({warnings.length} warnings)</span>
            </h3>
            <ul className="mt-3 max-h-40 space-y-1 overflow-auto text-xs">
              {[...errors, ...warnings].slice(0, 12).map((issue, index) => (
                <li
                  key={`${issue.code}-${issue.row ?? 'header'}-${index}`}
                  className={issue.severity === 'error' ? 'text-red-600' : 'text-amber-700'}
                >
                  {issue.row ? `Row ${issue.row}: ` : ''}
                  {issue.message}
                </li>
              ))}
              {errors.length + warnings.length === 0 && (
                <li className="text-slate-400">No issues detected.</li>
              )}
            </ul>
          </div>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn btn-primary"
          disabled={!preview?.ok || busy}
          onClick={onGenerate}
        >
          {busy ? 'Working…' : 'Generate seating plan'}
        </button>
        <span className="text-xs text-slate-500">
          Runs priority allocation, local search and independent validation.
        </span>
      </div>
    </section>
  )
}
