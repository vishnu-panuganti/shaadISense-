import { useState } from 'react'
import type { Guest, RSVP } from '../types'

type Filter = 'all' | 'confirmed' | 'elderly' | 'accessible' | 'keep-apart'

interface GuestPanelProps {
  guests: Guest[]
  assignments: Record<string, string>
  selectedGuestId: string | null
  query: string
  rsvpDirty: boolean
  busy: boolean
  onQueryChange: (query: string) => void
  onSelectGuest: (guestId: string) => void
  onRsvpChange: (guestId: string, rsvp: RSVP) => void
  onReoptimize: () => void
}

const FILTERS: Array<{ id: Filter; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'confirmed', label: 'Confirmed' },
  { id: 'elderly', label: 'Elderly' },
  { id: 'accessible', label: 'Wheelchair' },
  { id: 'keep-apart', label: 'Keep apart' },
]

export default function GuestPanel({
  guests,
  assignments,
  selectedGuestId,
  query,
  rsvpDirty,
  busy,
  onQueryChange,
  onSelectGuest,
  onRsvpChange,
  onReoptimize,
}: GuestPanelProps) {
  const [filter, setFilter] = useState<Filter>('confirmed')
  const needle = query.trim().toLowerCase()

  const visible = guests.filter((guest) => {
    if (filter === 'confirmed' && guest.rsvp !== 'confirmed') return false
    if (filter === 'elderly' && guest.guest_type !== 'elderly') return false
    if (filter === 'accessible' && !guest.accessibility_required) return false
    if (filter === 'keep-apart' && !guest.keep_apart_group) return false
    if (!needle) return true
    return [guest.guest_id, guest.name, guest.family_id, assignments[guest.guest_id] ?? '']
      .join(' ')
      .toLowerCase()
      .includes(needle)
  })

  return (
    <section className="card flex h-full min-h-[620px] flex-col !p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">Guests</h2>
        <span className="badge">{visible.length} shown</span>
      </div>

      <input
        className="input mt-3"
        placeholder="Search name, ID, family or table"
        value={query}
        onChange={(event) => onQueryChange(event.target.value)}
      />

      <div className="mt-3 flex flex-wrap gap-1.5">
        {FILTERS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setFilter(item.id)}
            className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
              filter === item.id ? 'bg-rose text-white' : 'bg-cream text-slate-600'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="mt-3 max-h-[480px] flex-1 space-y-1.5 overflow-auto pr-1">
        {visible.map((guest) => {
          const selected = guest.guest_id === selectedGuestId
          return (
            <div
              key={guest.guest_id}
              className={`rounded-lg border px-3 py-2 transition ${
                selected
                  ? 'border-emerald bg-emerald/5'
                  : 'border-rose/10 bg-white hover:border-rose/30'
              }`}
            >
              <button
                type="button"
                className="w-full text-left"
                onClick={() => onSelectGuest(guest.guest_id)}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-semibold text-ink">{guest.name}</span>
                  <span className="badge !px-2 !py-0.5">{assignments[guest.guest_id] ?? '—'}</span>
                </div>
                <div className="mt-1 flex flex-wrap gap-1 text-[10px] text-slate-500">
                  <span>{guest.guest_id}</span>
                  <span>· {guest.family_id}</span>
                  <span>· {guest.guest_type}</span>
                  {guest.accessibility_required && <span>· accessible</span>}
                  {guest.guardian_id && <span>· guardian {guest.guardian_id}</span>}
                  {guest.keep_apart_group && <span>· {guest.keep_apart_group}</span>}
                </div>
              </button>
              <select
                className="mt-2 w-full rounded border border-rose/15 bg-cream/60 px-2 py-1 text-xs"
                value={guest.rsvp}
                onChange={(event) => onRsvpChange(guest.guest_id, event.target.value as RSVP)}
              >
                <option value="confirmed">Confirmed</option>
                <option value="pending">Pending</option>
                <option value="declined">Declined</option>
              </select>
            </div>
          )
        })}
        {visible.length === 0 && (
          <p className="py-8 text-center text-sm text-slate-400">No guests match this filter.</p>
        )}
      </div>

      <button
        type="button"
        className={`btn mt-4 w-full ${rsvpDirty ? 'btn-primary' : ''}`}
        disabled={!rsvpDirty || busy}
        onClick={onReoptimize}
      >
        {busy ? 'Repairing…' : 'Apply RSVP changes & re-optimise'}
      </button>
    </section>
  )
}
