import type { PendingMove } from '../store/useAppStore'
import type {
  MoveResult,
  PlanPayload,
  ReoptDiff,
  ValidationReport,
} from '../types'

interface DetailsPanelProps {
  plan: PlanPayload
  validation: ValidationReport | null
  selectedGuestId: string | null
  selectedTableId: string | null
  pendingMove: PendingMove | null
  moveResult: MoveResult | null
  reoptDiff: ReoptDiff | null
  canUndo: boolean
  canRedo: boolean
  busy: boolean
  onCommit: () => void
  onUndo: () => void
  onRedo: () => void
}

function nameFor(plan: PlanPayload, guestId: string): string {
  return plan.guests.find((guest) => guest.guest_id === guestId)?.name ?? guestId
}

export default function DetailsPanel({
  plan,
  validation,
  selectedGuestId,
  selectedTableId,
  pendingMove,
  moveResult,
  reoptDiff,
  canUndo,
  canRedo,
  busy,
  onCommit,
  onUndo,
  onRedo,
}: DetailsPanelProps) {
  const selectedGuest = plan.guests.find((guest) => guest.guest_id === selectedGuestId) ?? null
  const selectedTable = plan.tables.find((table) => table.table_id === selectedTableId) ?? null
  const occupants = selectedTable
    ? plan.guests.filter(
        (guest) => guest.rsvp === 'confirmed' && plan.assignments[guest.guest_id] === selectedTable.table_id,
      )
    : []

  return (
    <section className="card flex h-full min-h-[620px] flex-col !p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Inspector</h2>
        <div className="flex gap-1">
          <button className="btn btn-ghost !px-2 !py-1" type="button" disabled={!canUndo || busy} onClick={onUndo}>
            Undo
          </button>
          <button className="btn btn-ghost !px-2 !py-1" type="button" disabled={!canRedo || busy} onClick={onRedo}>
            Redo
          </button>
        </div>
      </div>

      <div className="mt-4 space-y-3">
        <div className="rounded-xl border border-rose/10 bg-cream/50 p-3">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Selected guest</p>
          {selectedGuest ? (
            <>
              <p className="mt-1 text-sm font-bold text-ink">
                {selectedGuest.name} <span className="text-slate-400">({selectedGuest.guest_id})</span>
              </p>
              <div className="mt-2 flex flex-wrap gap-1">
                <span className="chip">Table {plan.assignments[selectedGuest.guest_id] ?? '—'}</span>
                <span className="chip">{selectedGuest.family_id}</span>
                <span className="chip">{selectedGuest.guest_type}</span>
                {selectedGuest.accessibility_required && <span className="chip">wheelchair</span>}
                {selectedGuest.keep_apart_group && <span className="chip">{selectedGuest.keep_apart_group}</span>}
              </div>
              <p className="mt-3 text-xs leading-relaxed text-slate-600">
                {plan.explanations[selectedGuest.guest_id] ?? 'No explanation available.'}
              </p>
              <p className="mt-2 text-xs text-slate-500">
                Click a table in the 3D venue to validate this guest's move.
              </p>
            </>
          ) : (
            <p className="mt-1 text-sm text-slate-400">
              Pick a guest marker or a row from the guest list.
            </p>
          )}
        </div>

        <div className="rounded-xl border border-rose/10 bg-cream/50 p-3">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Selected table</p>
          {selectedTable ? (
            <>
              <p className="mt-1 text-sm font-bold text-ink">
                {selectedTable.table_id} · {occupants.length}/{selectedTable.capacity} seats
              </p>
              <div className="mt-2 flex flex-wrap gap-1">
                <span className="chip">warmth {selectedTable.warmth_score}</span>
                {selectedTable.accessible && <span className="chip">accessible</span>}
                {selectedTable.near_door && <span className="chip">near door</span>}
              </div>
              <div className="mt-2 max-h-24 overflow-auto text-xs text-slate-600">
                {occupants.map((guest) => (
                  <div key={guest.guest_id}>· {guest.name}</div>
                ))}
                {occupants.length === 0 && <p className="text-slate-400">No confirmed guests seated here.</p>}
              </div>
            </>
          ) : (
            <p className="mt-1 text-sm text-slate-400">Click a table in the venue.</p>
          )}
        </div>

        <div className="rounded-xl border border-rose/10 bg-white p-3">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Pending move</p>
          {pendingMove ? (
            <>
              <p className="mt-1 text-sm font-semibold text-ink">
                {nameFor(plan, pendingMove.guestIds[0])} → {pendingMove.toTableId}
              </p>
              {moveResult ? (
                <p
                  className={`mt-2 rounded-lg px-3 py-2 text-xs font-medium ${
                    moveResult.ok ? 'bg-emerald/10 text-emerald' : 'bg-red-50 text-red-700'
                  }`}
                >
                  {moveResult.message}
                </p>
              ) : (
                <p className="mt-2 text-xs text-slate-400">Validating against hard constraints…</p>
              )}
              {moveResult && !moveResult.ok && (
                <ul className="mt-2 space-y-1 text-xs text-red-600">
                  {moveResult.violations.map((violation) => (
                    <li key={violation.code}>· {violation.code}: {violation.message}</li>
                  ))}
                </ul>
              )}
              <button
                type="button"
                className="btn btn-primary mt-3 w-full"
                disabled={!moveResult?.ok || busy}
                onClick={onCommit}
              >
                {busy ? 'Committing…' : 'Commit move'}
              </button>
            </>
          ) : (
            <p className="mt-1 text-sm text-slate-400">Select a guest, then a target table.</p>
          )}
        </div>

        {reoptDiff && (
          <div className="rounded-xl border border-emerald/20 bg-emerald/5 p-3">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald">Re-optimisation diff</p>
            <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
              <span>Guests added</span><strong>{reoptDiff.guestsAdded.length}</strong>
              <span>Guests removed</span><strong>{reoptDiff.guestsRemoved.length}</strong>
              <span>Guests moved</span><strong>{reoptDiff.guestsMoved.length}</strong>
              <span>Tables affected</span><strong>{reoptDiff.tablesAffected.length}</strong>
              <span>Soft score</span>
              <strong>{reoptDiff.beforeSoftScore.toFixed(1)} → {reoptDiff.afterSoftScore.toFixed(1)}</strong>
            </div>
            {reoptDiff.guestsMoved.length > 0 && (
              <p className="mt-2 text-xs text-slate-600">
                Moved: {reoptDiff.guestsMoved.map((id) => nameFor(plan, id)).join(', ')}
              </p>
            )}
          </div>
        )}

        {validation && validation.softScore.unmetPreferences.length > 0 && (
          <details className="rounded-xl border border-rose/10 bg-white p-3 text-xs">
            <summary className="cursor-pointer font-semibold text-ink">
              {validation.softScore.unmetPreferences.length} unmet soft preference(s)
            </summary>
            <ul className="mt-2 max-h-32 space-y-1 overflow-auto text-slate-500">
              {validation.softScore.unmetPreferences.slice(0, 12).map((item) => (
                <li key={item}>· {item}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </section>
  )
}
