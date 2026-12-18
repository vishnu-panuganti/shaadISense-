import { useMemo } from 'react'
import { Canvas, type ThreeEvent } from '@react-three/fiber'
import { Html, OrbitControls } from '@react-three/drei'
import type { Guest, Table } from '../types'

interface VenueSceneProps {
  tables: Table[]
  guests: Guest[]
  assignments: Record<string, string>
  selectedGuestId?: string | null
  selectedTableId?: string | null
  pendingTableId?: string | null
  moveOk?: boolean | null
  onSelectGuest: (guestId: string) => void
  onSelectTable: (tableId: string) => void
}

const SCALE = 1 / 6
const FAMILY_COLORS = [
  '#b44768',
  '#1f8a70',
  '#3b82f6',
  '#a855f7',
  '#f59e0b',
  '#0ea5e9',
  '#ef4444',
  '#14b8a6',
]

function familyColor(familyId: string | null | undefined): string {
  if (!familyId) return '#64748b'
  let hash = 0
  for (let index = 0; index < familyId.length; index += 1) {
    hash = (hash * 31 + familyId.charCodeAt(index)) % FAMILY_COLORS.length
  }
  return FAMILY_COLORS[hash]
}

interface GuestMarkerProps {
  guest: Guest
  index: number
  capacity: number
  selected: boolean
  onSelectGuest: (guestId: string) => void
}

function GuestMarker({ guest, index, capacity, selected, onSelectGuest }: GuestMarkerProps) {
  const angle = (index / Math.max(capacity, 1)) * Math.PI * 2 - Math.PI / 2
  const radius = 0.62
  const color = selected
    ? '#fb7185'
    : guest.accessibility_required
      ? '#2563eb'
      : guest.guest_type === 'elderly'
        ? '#a855f7'
        : guest.guest_type === 'child'
          ? '#f59e0b'
          : familyColor(guest.family_id)

  const handleClick = (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation()
    onSelectGuest(guest.guest_id)
  }

  return (
    <mesh
      position={[Math.cos(angle) * radius, 0.1, Math.sin(angle) * radius]}
      scale={selected ? 1.5 : 1}
      onClick={handleClick}
    >
      <sphereGeometry args={[0.055, 10, 10]} />
      <meshStandardMaterial
        color={color}
        emissive={selected ? '#fb7185' : '#000000'}
        emissiveIntensity={selected ? 0.6 : 0}
      />
    </mesh>
  )
}

interface TableMarkerProps {
  table: Table
  guests: Guest[]
  selected: boolean
  pending: boolean
  moveOk: boolean | null
  selectedGuestId: string | null
  onSelectGuest: (guestId: string) => void
  onSelectTable: (tableId: string) => void
}

function TableMarker({
  table,
  guests,
  selected,
  pending,
  moveOk,
  selectedGuestId,
  onSelectGuest,
  onSelectTable,
}: TableMarkerProps) {
  const color = pending
    ? moveOk === false
      ? '#dc2626'
      : moveOk === true
        ? '#16a34a'
        : '#6366f1'
    : selected
      ? '#1f8a70'
      : table.accessible
        ? '#3b82f6'
        : table.near_door
          ? '#f59e0b'
          : '#b44768'

  const handleTableClick = (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation()
    onSelectTable(table.table_id)
  }

  return (
    <group position={[table.position_x * SCALE, 0, table.position_z * SCALE]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} onClick={handleTableClick}>
        <circleGeometry args={[0.44, 32]} />
        <meshStandardMaterial color={color} transparent opacity={0.88} />
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]} onClick={handleTableClick}>
        <ringGeometry args={[0.45, 0.49, 32]} />
        <meshStandardMaterial
          color={guests.length >= table.capacity ? '#dc2626' : '#ffffff'}
          transparent
          opacity={0.7}
        />
      </mesh>
      {table.warmth_score >= 9 && (
        <mesh position={[0, 0.22, 0]}>
          <sphereGeometry args={[0.09, 12, 12]} />
          <meshStandardMaterial color="#fbbf24" emissive="#f59e0b" emissiveIntensity={0.5} />
        </mesh>
      )}
      {guests.slice(0, table.capacity).map((guest, index) => (
        <GuestMarker
          key={guest.guest_id}
          guest={guest}
          index={index}
          capacity={table.capacity}
          selected={guest.guest_id === selectedGuestId}
          onSelectGuest={onSelectGuest}
        />
      ))}
      <Html position={[0, 0.8, 0]} center style={{ pointerEvents: 'none' }}>
        <span
          style={{
            display: 'inline-block',
            padding: '2px 6px',
            borderRadius: 999,
            background: 'rgba(23, 32, 42, 0.86)',
            color: '#fff',
            fontSize: 10,
            fontWeight: 700,
            whiteSpace: 'nowrap',
          }}
        >
          {table.table_id} · {guests.length}/{table.capacity}
        </span>
      </Html>
    </group>
  )
}

export default function VenueScene({
  tables,
  guests,
  assignments,
  selectedGuestId = null,
  selectedTableId = null,
  pendingTableId = null,
  moveOk = null,
  onSelectGuest,
  onSelectTable,
}: VenueSceneProps) {
  const guestsByTable = useMemo(() => {
    const result = new Map<string, Guest[]>()
    for (const table of tables) result.set(table.table_id, [])
    for (const guest of guests) {
      const tableId = assignments[guest.guest_id]
      if (!tableId || guest.rsvp !== 'confirmed') continue
      result.get(tableId)?.push(guest)
    }
    return result
  }, [tables, guests, assignments])

  return (
    <Canvas camera={{ position: [0, 18, 0.01], fov: 45 }}>
      <ambientLight intensity={1} />
      <directionalLight position={[5, 12, 4]} intensity={1.1} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.05, 0]}>
        <planeGeometry args={[12, 10]} />
        <meshStandardMaterial color="#f8f1e8" />
      </mesh>
      <gridHelper args={[12, 12, '#e5d7c8', '#efe6dc']} position={[0, -0.03, 0]} />
      {tables.map((table) => (
        <TableMarker
          key={table.table_id}
          table={table}
          guests={guestsByTable.get(table.table_id) ?? []}
          selected={table.table_id === selectedTableId}
          pending={table.table_id === pendingTableId}
          moveOk={moveOk}
          selectedGuestId={selectedGuestId}
          onSelectGuest={onSelectGuest}
          onSelectTable={onSelectTable}
        />
      ))}
      <OrbitControls enablePan={false} maxPolarAngle={Math.PI / 2.1} minPolarAngle={0.2} />
    </Canvas>
  )
}
