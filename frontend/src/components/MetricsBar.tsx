import type { PlanMetrics, ValidationReport } from '../types'

interface MetricsBarProps {
  metrics: PlanMetrics
  validation: ValidationReport | null
  guestsMoved: number
}

interface MetricProps {
  label: string
  value: string | number
  tone?: 'default' | 'good' | 'bad'
}

function Metric({ label, value, tone = 'default' }: MetricProps) {
  const color =
    tone === 'good'
      ? 'text-emerald'
      : tone === 'bad'
        ? 'text-red-600'
        : 'text-ink'
  return (
    <div className="min-w-[110px] rounded-xl border border-rose/10 bg-cream/60 px-3 py-2">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-0.5 text-lg font-bold ${color}`}>{value}</p>
    </div>
  )
}

export default function MetricsBar({ metrics, validation, guestsMoved }: MetricsBarProps) {
  const hard = metrics.hardViolations
  return (
    <section className="card !p-4">
      <div className="flex flex-wrap items-center gap-3">
        <Metric label="Confirmed" value={metrics.confirmedGuests} />
        <Metric label="Assigned" value={metrics.assignedGuests} />
        <Metric label="Tables used" value={metrics.tablesUsed} />
        <Metric label="Soft score" value={metrics.softScore.toFixed(1)} tone="good" />
        <Metric
          label="Hard violations"
          value={hard}
          tone={hard === 0 ? 'good' : 'bad'}
        />
        <Metric label="Guests moved" value={guestsMoved} />
        <Metric label="Tables affected" value={metrics.tablesAffected} />
        {validation && (
          <span className="badge ml-auto">
            {validation.valid ? 'Validated' : `${validation.violations.length} issue(s)`}
          </span>
        )}
      </div>
    </section>
  )
}
