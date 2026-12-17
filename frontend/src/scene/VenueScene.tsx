import { Canvas } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import type { Table } from '../types'

interface VenueSceneProps {
  tables: Table[]
  selectedTableId?: string | null
}

function TableMarker({ table, selected }: { table: Table; selected: boolean }) {
  const color = selected ? '#1f8a70' : table.accessible ? '#3b82f6' : table.near_door ? '#f59e0b' : '#b44768'

  return (
    <group position={[table.position_x / 6, 0, table.position_z / 6]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <circleGeometry args={[0.42, 24]} />
        <meshStandardMaterial color={color} transparent opacity={0.85} />
      </mesh>
      {table.warmth_score >= 9 && (
        <mesh position={[0, 0.22, 0]}>
          <sphereGeometry args={[0.1, 12, 12]} />
          <meshStandardMaterial color="#fbbf24" />
        </mesh>
      )}
    </group>
  )
}

/**
 * Fixed top-down venue view. Day 3 wires real venue data and drag/drop into this
 * component; Day 1 only establishes the React Three Fiber scaffold.
 */
export default function VenueScene({ tables, selectedTableId = null }: VenueSceneProps) {
  return (
    <Canvas camera={{ position: [0, 22, 0.01], fov: 45 }} orthographic={false}>
      <ambientLight intensity={0.9} />
      <directionalLight position={[5, 12, 4]} intensity={1.1} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.05, 0]}>
        <planeGeometry args={[12, 10]} />
        <meshStandardMaterial color="#f5eee6" />
      </mesh>
      {tables.map((table) => (
        <TableMarker
          key={table.table_id}
          table={table}
          selected={table.table_id === selectedTableId}
        />
      ))}
      <OrbitControls enablePan={false} maxPolarAngle={Math.PI / 2.1} minPolarAngle={0.2} />
    </Canvas>
  )
}
