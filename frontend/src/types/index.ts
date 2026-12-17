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
}

export interface ConstraintResult {
  code: string
  ok: boolean
  message: string
  affected: string[]
  details: Record<string, unknown>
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
