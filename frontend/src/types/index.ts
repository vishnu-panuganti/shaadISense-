export type RSVP = 'confirmed' | 'declined' | 'pending'
export type GuestType = 'elderly' | 'adult' | 'child'

export interface Guest {
  guest_id: string
  name: string
  family_id: string
  rsvp: RSVP
  guest_type: GuestType
  guardian_id: string | null
  accessibility_required: boolean
  friend_group: string | null
  keep_apart_group: string | null
  seating_preference: string | null
}

export interface Table {
  table_id: string
  capacity: number
  position_x: number
  position_z: number
  warmth_score: number
  near_door: boolean
  accessible: boolean
  accessible_route: boolean
  emergency_route_access: boolean
}

export interface VenuePayload {
  venueId: string
  name: string
  description: string
  tables: Table[]
}

export interface ValidationIssue {
  row: number | null
  column: string | null
  code: string
  message: string
  severity: 'error' | 'warning'
}

export interface NormalizationPreview {
  ok: boolean
  guests: Guest[]
  issues: ValidationIssue[]
  stats: Record<string, string | number>
  planId?: string
  rawCsvUri?: string
}

export interface ConstraintResult {
  code: string
  ok: boolean
  message: string
  affected: string[]
  details: Record<string, unknown>
}

export interface SoftScore {
  score: number
  maxScore: number
  subscores: Record<string, number>
  unmetPreferences: string[]
}

export interface ValidationReport {
  valid: boolean
  hardViolationCount: number
  hardResults: ConstraintResult[]
  violations: Array<Pick<ConstraintResult, 'code' | 'message' | 'affected'>>
  softScore: SoftScore
}

export interface PlanPayload {
  planId: string
  version: number
  previousPlanId: string | null
  guests: Guest[]
  tables: Table[]
  assignments: Record<string, string>
  explanations: Record<string, string>
}

export interface PlanMetrics {
  confirmedGuests: number
  assignedGuests: number
  tablesUsed: number
  hardViolations: number
  softScore: number
  guestsMoved: number
  tablesAffected: number
  unmetPreferences: string[]
}

export interface UploadResponse extends NormalizationPreview {}

export interface GenerateResponse {
  success: boolean
  planId: string
  plan?: PlanPayload
  validation?: ValidationReport
  metrics?: PlanMetrics
  infeasibilityReason?: string | null
  stats?: Record<string, unknown>
}

export interface GetPlanResponse {
  success: boolean
  plan: PlanPayload
  validation: ValidationReport
  metrics: PlanMetrics
}

export interface MoveResult {
  ok: boolean
  message: string
  hardResults: ConstraintResult[]
  violations: Array<Pick<ConstraintResult, 'code' | 'message' | 'affected'>>
  assignments: Record<string, string>
  softScore: SoftScore
  planId?: string
  success?: boolean
}

export interface PlanMutationResponse {
  success: boolean
  planId: string
  message?: string
  plan?: PlanPayload
  validation?: ValidationReport
  metrics?: PlanMetrics
  violations?: Array<Pick<ConstraintResult, 'code' | 'message' | 'affected'>>
}

export interface ReoptDiff {
  guestsAdded: string[]
  guestsRemoved: string[]
  guestsChanged: string[]
  guestsMoved: string[]
  movedGuestIds: string[]
  tablesAffected: string[]
  beforeSoftScore: number
  afterSoftScore: number
  hardViolations: number | null
  usedFallback: boolean
}

export interface ReoptimizeResponse {
  success: boolean
  planId: string
  diff: ReoptDiff
  plan?: PlanPayload
  validation?: ValidationReport
  metrics?: PlanMetrics
  infeasibilityReason?: string
  stats?: Record<string, unknown>
}

export interface HistorySnapshot {
  plan: PlanPayload
  validation: ValidationReport
  metrics: PlanMetrics
}
