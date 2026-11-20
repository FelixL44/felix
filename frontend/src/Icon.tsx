import { pixelIcon, type IconName } from './pixel'

/** Pixel-Icon in der Schriftfarbe. Ganzzahliges Vielfaches auf Retina (1,5 × 2 = 3 Gerätepixel), damit es scharf bleibt. */
export function Icon({ name, scale = 1.5, className = '' }: { name: IconName; scale?: number; className?: string }) {
  const { width, height, d } = pixelIcon(name)
  return (
    <svg aria-hidden width={width * scale} height={height * scale} viewBox={`0 0 ${width} ${height}`}
      shapeRendering="crispEdges" fill="currentColor" className={`shrink-0 ${className}`}>
      <path d={d} />
    </svg>
  )
}
