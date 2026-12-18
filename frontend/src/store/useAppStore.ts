import { create } from 'zustand'
import type {
  HistorySnapshot,
  MoveResult,
  PlanMetrics,
  PlanMutationResponse,
  PlanPayload,
  RSVP,
  ReoptDiff,
  ReoptimizeResponse,
  UploadResponse,
  ValidationReport,
  VenuePayload,
} from '../types'

export interface PendingMove {
  guestIds: string[]
  toTableId: string
  fromTableId?: string | null
}

interface AppState {
  phase: 'upload' | 'planning'
  fileName: string | null
  uploadPreview: UploadResponse | null
  venue: VenuePayload | null
  plan: PlanPayload | null
  validation: ValidationReport | null
  metrics: PlanMetrics | null
  selectedGuestId: string | null
  selectedTableId: string | null
  pendingMove: PendingMove | null
  moveResult: MoveResult | null
  reoptDiff: ReoptDiff | null
  history: HistorySnapshot[]
  redoStack: HistorySnapshot[]
  busy: boolean
  error: string | null
  notice: string | null
  guestQuery: string
  rsvpDirty: boolean

  setBusy: (busy: boolean) => void
  setError: (error: string | null) => void
  setNotice: (notice: string | null) => void
  setUpload: (fileName: string, preview: UploadResponse) => void
  setVenue: (venue: VenuePayload) => void
  setPlanResult: (
    plan: PlanPayload,
    validation: ValidationReport,
    metrics: PlanMetrics,
  ) => void
  applyMutation: (response: PlanMutationResponse) => void
  applyReoptimize: (
    response: ReoptimizeResponse,
    previous: HistorySnapshot | null,
  ) => void
  pushHistory: (snapshot: HistorySnapshot) => void
  applyUndo: (response: PlanMutationResponse) => void
  applyRedo: (response: PlanMutationResponse) => void
  selectGuest: (guestId: string | null) => void
  selectTable: (tableId: string | null) => void
  setPendingMove: (move: PendingMove | null) => void
  setMoveResult: (result: MoveResult | null) => void
  setReoptDiff: (diff: ReoptDiff | null) => void
  setGuestQuery: (query: string) => void
  setGuestRsvp: (guestId: string, rsvp: RSVP) => void
  clearRsvpDirty: () => void
  reset: () => void
}

export function snapshotFromState(state: AppState): HistorySnapshot | null {
  if (!state.plan || !state.validation || !state.metrics) return null
  return {
    plan: state.plan,
    validation: state.validation,
    metrics: state.metrics,
  }
}

function mutationUpdates(
  response: PlanMutationResponse,
  state: Pick<AppState, 'plan' | 'validation' | 'metrics'>,
) {
  return {
    plan: response.plan ?? state.plan,
    validation: response.validation ?? state.validation,
    metrics: response.metrics ?? state.metrics,
    pendingMove: null,
    moveResult: null,
  }
}

const initialState = {
  phase: 'upload' as const,
  fileName: null,
  uploadPreview: null,
  venue: null,
  plan: null,
  validation: null,
  metrics: null,
  selectedGuestId: null,
  selectedTableId: null,
  pendingMove: null,
  moveResult: null,
  reoptDiff: null,
  history: [] as HistorySnapshot[],
  redoStack: [] as HistorySnapshot[],
  busy: false,
  error: null,
  notice: null,
  guestQuery: '',
  rsvpDirty: false,
}

export const useAppStore = create<AppState>((set) => ({
  ...initialState,

  setBusy: (busy) => set({ busy }),
  setError: (error) => set({ error }),
  setNotice: (notice) => set({ notice }),

  setUpload: (fileName, preview) =>
    set({
      fileName,
      uploadPreview: preview,
      error: null,
      notice: preview.ok
        ? `${preview.stats.confirmed ?? 0} confirmed guests ready to optimise.`
        : 'Fix the CSV errors before generating a plan.',
    }),

  setVenue: (venue) => set({ venue }),

  setPlanResult: (plan, validation, metrics) =>
    set({
      phase: 'planning',
      plan,
      validation,
      metrics,
      selectedGuestId: null,
      selectedTableId: null,
      pendingMove: null,
      moveResult: null,
      reoptDiff: null,
      history: [],
      redoStack: [],
      rsvpDirty: false,
      error: null,
      notice: 'Seating plan generated and independently validated.',
    }),

  applyMutation: (response) =>
    set((state) => ({
      ...mutationUpdates(response, state),
      error: response.success ? state.error : response.message ?? 'Move rejected.',
      notice: response.success ? 'Move committed.' : state.notice,
    })),

  applyReoptimize: (response, previous) =>
    set((state) => ({
      plan: response.plan ?? state.plan,
      validation: response.validation ?? state.validation,
      metrics: response.metrics ?? state.metrics,
      reoptDiff: response.diff,
      rsvpDirty: false,
      pendingMove: null,
      moveResult: null,
      selectedGuestId: null,
      selectedTableId: null,
      history: previous ? [...state.history, previous] : state.history,
      redoStack: [],
      error: null,
      notice: response.diff.guestsMoved.length
        ? `Re-optimised with ${response.diff.guestsMoved.length} guest(s) moved.`
        : 'RSVP changes applied without moving other guests.',
    })),

  pushHistory: (snapshot) =>
    set((state) => ({
      history: [...state.history, snapshot],
      redoStack: [],
    })),

  applyUndo: (response) =>
    set((state) => {
      const previous = state.history[state.history.length - 1]
      const current = snapshotFromState(state)
      return {
        ...mutationUpdates(response, state),
        history: state.history.slice(0, -1),
        redoStack: current ? [...state.redoStack, current] : state.redoStack,
        notice: previous ? 'Undid the last committed change.' : state.notice,
      }
    }),

  applyRedo: (response) =>
    set((state) => {
      const next = state.redoStack[state.redoStack.length - 1]
      const current = snapshotFromState(state)
      return {
        ...mutationUpdates(response, state),
        redoStack: state.redoStack.slice(0, -1),
        history: current ? [...state.history, current] : state.history,
        notice: next ? 'Redid the change.' : state.notice,
      }
    }),

  selectGuest: (selectedGuestId) =>
    set({ selectedGuestId, pendingMove: null, moveResult: null }),

  selectTable: (selectedTableId) => set({ selectedTableId }),

  setPendingMove: (pendingMove) => set({ pendingMove, moveResult: null }),
  setMoveResult: (moveResult) => set({ moveResult }),
  setReoptDiff: (reoptDiff) => set({ reoptDiff }),
  setGuestQuery: (guestQuery) => set({ guestQuery }),

  setGuestRsvp: (guestId, rsvp) =>
    set((state) => {
      if (!state.plan) return state
      return {
        plan: {
          ...state.plan,
          guests: state.plan.guests.map((guest) =>
            guest.guest_id === guestId ? { ...guest, rsvp } : guest,
          ),
        },
        rsvpDirty: true,
        notice: 'RSVP changed. Click Re-optimise to repair the plan.',
      }
    }),

  clearRsvpDirty: () => set({ rsvpDirty: false }),

  reset: () => set({ ...initialState }),
}))

export const getSnapshot = () => snapshotFromState(useAppStore.getState())
