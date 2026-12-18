import { useCallback, useEffect, useRef } from 'react'
import { api } from './api/client'
import DetailsPanel from './components/DetailsPanel'
import GuestPanel from './components/GuestPanel'
import MetricsBar from './components/MetricsBar'
import UploadPanel from './components/UploadPanel'
import VenueScene from './scene/VenueScene'
import { getSnapshot, useAppStore } from './store/useAppStore'
import type { HistorySnapshot, RSVP } from './types'

const FALLBACK_VENUE_ID = 'winter_banquet_hall_v1'

function messageFrom(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback
}

export default function App() {
  const {
    phase,
    fileName,
    uploadPreview,
    venue,
    plan,
    validation,
    metrics,
    selectedGuestId,
    selectedTableId,
    pendingMove,
    moveResult,
    reoptDiff,
    history,
    redoStack,
    busy,
    error,
    notice,
    guestQuery,
    rsvpDirty,
    setBusy,
    setError,
    setUpload,
    setVenue,
    setPlanResult,
    applyMutation,
    applyReoptimize,
    pushHistory,
    applyUndo,
    applyRedo,
    selectGuest,
    selectTable,
    setPendingMove,
    setMoveResult,
    setReoptDiff,
    setGuestQuery,
    setGuestRsvp,
    reset,
  } = useAppStore()

  const moveRequestRef = useRef(0)

  useEffect(() => {
    let active = true
    api
      .getVenue()
      .then((payload) => {
        if (active) setVenue(payload)
      })
      .catch((cause: unknown) => {
        if (active) setError(`${messageFrom(cause, 'Could not load the venue.')} Start the local API before using the planner.`)
      })
    return () => {
      active = false
    }
  }, [setError, setVenue])

  const run = useCallback(
    async (work: () => Promise<void>) => {
      setBusy(true)
      setError(null)
      try {
        await work()
      } catch (cause: unknown) {
        setError(messageFrom(cause, 'The request failed. Check the local API and try again.'))
      } finally {
        setBusy(false)
      }
    },
    [setBusy, setError],
  )

  const handleFile = (file: File | undefined) => {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setError('Please upload a .csv file.')
      return
    }
    void run(async () => {
      const content = await file.text()
      const preview = await api.uploadCsv(file.name, content)
      setUpload(file.name, preview)
      if (!preview.ok) setError('Fix the highlighted CSV errors before generating a plan.')
    })
  }

  const handleSample = () => {
    void run(async () => {
      const sample = await api.getSampleCsv()
      const preview = await api.uploadCsv(sample.filename, sample.content)
      setUpload(sample.filename, preview)
    })
  }

  const handleGenerate = () => {
    void run(async () => {
      const response = await api.generatePlan()
      if (
        !response.success ||
        !response.plan ||
        !response.validation ||
        !response.metrics
      ) {
        setError(response.infeasibilityReason ?? 'Seating plan generation failed.')
        return
      }
      setPlanResult(response.plan, response.validation, response.metrics)
    })
  }

  const handleSelectGuest = (guestId: string) => {
    moveRequestRef.current += 1
    selectGuest(guestId)
    selectTable(null)
  }

  const handleTableClick = (tableId: string) => {
    selectTable(tableId)
    if (!plan || !selectedGuestId) return

    const move = {
      guestIds: [selectedGuestId],
      toTableId: tableId,
      fromTableId: plan.assignments[selectedGuestId] ?? null,
    }
    const requestId = ++moveRequestRef.current
    setPendingMove(move)
    void run(async () => {
      const result = await api.validateMove(move)
      if (requestId === moveRequestRef.current) setMoveResult(result)
    })
  }

  const handleCommit = () => {
    if (!pendingMove) return
    void run(async () => {
      const snapshot = getSnapshot()
      const response = await api.commitMove(pendingMove)
      if (response.success && snapshot) pushHistory(snapshot)
      applyMutation(response)
    })
  }

  const handleUndo = () => {
    if (!history.length) return
    void run(async () => {
      const target = history[history.length - 1]
      const response = await api.restorePlan(target)
      if (!response.success) {
        setError(response.message ?? 'Undo failed because that snapshot is no longer valid.')
        return
      }
      applyUndo(response)
    })
  }

  const handleRedo = () => {
    if (!redoStack.length) return
    void run(async () => {
      const target = redoStack[redoStack.length - 1]
      const response = await api.restorePlan(target)
      if (!response.success) {
        setError(response.message ?? 'Redo failed because that snapshot is no longer valid.')
        return
      }
      applyRedo(response)
    })
  }

  const handleRsvpChange = (guestId: string, nextRsvp: RSVP) => {
    setReoptDiff(null)
    setGuestRsvp(guestId, nextRsvp)
  }

  const handleReoptimize = () => {
    if (!plan) return
    void run(async () => {
      let previous: HistorySnapshot | null = getSnapshot()
      try {
        const current = await api.getPlan()
        previous = {
          plan: current.plan,
          validation: current.validation,
          metrics: current.metrics,
        }
      } catch {
        // Keep the local snapshot if the backend cannot be read for history.
      }

      const response = await api.reoptimize(
        plan.guests,
        venue?.venueId ?? FALLBACK_VENUE_ID,
      )
      if (
        !response.success ||
        !response.plan ||
        !response.validation ||
        !response.metrics
      ) {
        setError(response.infeasibilityReason ?? 'RSVP re-optimisation failed.')
        return
      }
      applyReoptimize(response, previous)
    })
  }

  return (
    <main className="min-h-screen bg-cream px-4 py-8 sm:px-6">
      <div className="mx-auto max-w-[1800px] space-y-5">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.22em] text-rose">
              Winter wedding seating intelligence
            </p>
            <h1 className="mt-2 text-4xl font-bold tracking-tight text-ink">ShaadiSense 3D</h1>
            <p className="mt-2 max-w-3xl text-sm text-slate-600">
              Upload guests, generate a validated seating plan, then move guests in the venue and
              repair RSVP changes without disturbing the rest of the room.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="badge">Hackathon build · Day 3</span>
            {phase === 'planning' && (
              <button type="button" className="btn" onClick={reset} disabled={busy}>
                New CSV
              </button>
            )}
          </div>
        </header>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700"
          >
            {error}
          </div>
        )}
        {notice && !error && (
          <div className="rounded-xl border border-emerald/20 bg-emerald/5 px-4 py-3 text-sm font-medium text-emerald">
            {notice}
          </div>
        )}

        {phase === 'upload' || !plan || !metrics ? (
          <UploadPanel
            fileName={fileName}
            preview={uploadPreview}
            busy={busy}
            onFile={handleFile}
            onSample={handleSample}
            onGenerate={handleGenerate}
            onClear={reset}
          />
        ) : (
          <>
            <MetricsBar
              metrics={metrics}
              validation={validation}
              guestsMoved={reoptDiff?.guestsMoved.length ?? metrics.guestsMoved}
            />

            <div className="grid gap-5 xl:grid-cols-[320px_minmax(0,1fr)_360px]">
              <GuestPanel
                guests={plan.guests}
                assignments={plan.assignments}
                selectedGuestId={selectedGuestId}
                query={guestQuery}
                rsvpDirty={rsvpDirty}
                busy={busy}
                onQueryChange={setGuestQuery}
                onSelectGuest={handleSelectGuest}
                onRsvpChange={handleRsvpChange}
                onReoptimize={handleReoptimize}
              />

              <section className="card !p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold">3D venue</h2>
                    <p className="text-xs text-slate-500">
                      {venue?.name ?? 'Winter banquet hall'} · plan {plan.planId} · version{' '}
                      {plan.version}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5 text-[10px]">
                    <span className="chip">family colours</span>
                    <span className="chip">blue = accessible</span>
                    <span className="chip">gold = warm</span>
                  </div>
                </div>
                <div className="h-[620px] overflow-hidden rounded-xl border border-rose/10 bg-[#f8f1e8]">
                  <VenueScene
                    tables={plan.tables}
                    guests={plan.guests}
                    assignments={plan.assignments}
                    selectedGuestId={selectedGuestId}
                    selectedTableId={selectedTableId}
                    pendingTableId={pendingMove?.toTableId ?? null}
                    moveOk={moveResult?.ok ?? null}
                    onSelectGuest={handleSelectGuest}
                    onSelectTable={handleTableClick}
                  />
                </div>
                <p className="mt-3 text-xs text-slate-500">
                  Select a guest (marker or list), then click a target table. Invalid moves are
                  rejected with the exact hard rule before they can be committed.
                </p>
              </section>

              <DetailsPanel
                plan={plan}
                validation={validation}
                selectedGuestId={selectedGuestId}
                selectedTableId={selectedTableId}
                pendingMove={pendingMove}
                moveResult={moveResult}
                reoptDiff={reoptDiff}
                canUndo={history.length > 0}
                canRedo={redoStack.length > 0}
                busy={busy}
                onCommit={handleCommit}
                onUndo={handleUndo}
                onRedo={handleRedo}
              />
            </div>
          </>
        )}
      </div>
    </main>
  )
}
