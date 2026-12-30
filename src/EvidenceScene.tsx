import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Component, useEffect, useMemo, useRef, type ReactNode } from 'react'
import { EdgesGeometry, IcosahedronGeometry, type Group } from 'three'

class SceneBoundary extends Component<{ children: ReactNode; fallback: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() { return this.state.failed ? this.props.fallback : this.props.children }
}

function Lattice({ stage }: { stage: number }) {
  const group = useRef<Group>(null)
  const { viewport } = useThree()
  const edges = useMemo(() => {
    const solid = new IcosahedronGeometry(1.26, 1)
    const geometry = new EdgesGeometry(solid, 1)
    solid.dispose()
    return geometry
  }, [])
  useEffect(() => () => edges.dispose(), [edges])
  useFrame(({ clock }, delta) => {
    if (!group.current) return
    group.current.rotation.y += delta * 0.18
    group.current.rotation.x = .16 + Math.sin(clock.elapsedTime * .55) * .12
  })
  return (
    <group position={[.13, .55, 0]}
      rotation={[.18, .3, -.16]} scale={Math.min(viewport.width / 4.65, viewport.height / 5.4, 1.18)}>
      <mesh rotation={[1.06, .36, -.13]}>
        <torusGeometry args={[1.87, .012, 8, 120]} />
        <meshBasicMaterial color={stage >= 2 ? '#d9ff83' : '#b0a2ec'} transparent opacity={.86} />
      </mesh>
      <mesh rotation={[1.37, -.44, .34]}>
        <torusGeometry args={[2.13, .005, 8, 120]} />
        <meshBasicMaterial color="#dbcaff" transparent opacity={.7} />
      </mesh>
      <group ref={group} rotation={[.18, .25, -.1]}>
        <mesh>
          <icosahedronGeometry args={[1.22, 1]} />
          <meshBasicMaterial color="#ae77ff" transparent opacity={.32} depthWrite={false} />
        </mesh>
        <lineSegments geometry={edges}>
          <lineBasicMaterial color="#eee2ff" transparent opacity={.85} />
        </lineSegments>
        <mesh rotation={[.2, .6, .3]} scale={.39}>
          <icosahedronGeometry args={[1, 0]} />
          <meshBasicMaterial color="#dcff91" transparent opacity={.9} />
        </mesh>
      </group>
      <mesh position={[1.54, .7, -.12]}>
        <sphereGeometry args={[.036, 12, 12]} />
        <meshBasicMaterial color="#e4ffa9" />
      </mesh>
      <mesh position={[-1.55, -.9, .22]}>
        <sphereGeometry args={[.028, 12, 12]} />
        <meshBasicMaterial color="#b39cf6" />
      </mesh>
    </group>
  )
}

export default function EvidenceScene({ stage, reducedMotion }: { stage: number; reducedMotion: boolean }) {
  const fallback = <div className="scene-fallback"><i /><i /><i /><b /></div>
  return <div className="scene" aria-hidden="true">
    <SceneBoundary fallback={fallback}>
      <Canvas dpr={[1, 1.5]} camera={{ position: [0, 0, 5.4], fov: 43 }}
        frameloop={reducedMotion ? 'demand' : 'always'} fallback={fallback}>
        <Lattice stage={stage} />
      </Canvas>
    </SceneBoundary>
  </div>
}
