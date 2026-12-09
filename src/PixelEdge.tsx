import { useEffect, useRef } from 'react'

type PixelEdgeProps = {
  /* Color of the section above the band. */
  from: string
  /* Color of the section below the band. */
  to: string
}

/* ~10px cells, matching the reference's dissolve grid. */
const CELL = 10
const MIN_COVERAGE = 0.06

function hash2(x: number, y: number) {
  let h = x * 374761393 + y * 668265263
  h = (h ^ (h >>> 13)) * 1274126177
  h ^= h >>> 16
  return (h >>> 0) / 4294967295
}

export function PixelEdge({ from, to }: PixelEdgeProps) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return
    let frame = 0

    const paint = () => {
      const width = canvas.clientWidth
      const height = canvas.clientHeight
      if (!width || !height) return
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      const ctx = canvas.getContext('2d')
      if (!ctx) return
      ctx.clearRect(0, 0, canvas.width, canvas.height)
      ctx.fillStyle = to
      const cell = CELL * dpr
      const cols = Math.ceil(canvas.width / cell)
      const rows = Math.ceil(canvas.height / cell)
      const span = Math.max(1, rows - 1)
      for (let y = 0; y < rows; y++) {
        const coverage = MIN_COVERAGE + (1 - MIN_COVERAGE) * (y / span)
        for (let x = 0; x < cols; x++) {
          if (hash2(x, y) < coverage) {
            ctx.fillRect(x * cell, y * cell, Math.ceil(cell), Math.ceil(cell))
          }
        }
      }
    }

    paint()
    const onResize = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(paint)
    }
    window.addEventListener('resize', onResize)
    return () => {
      window.removeEventListener('resize', onResize)
      cancelAnimationFrame(frame)
    }
  }, [to])

  return (
    <div className="lp-pixel-edge" style={{ background: from }} aria-hidden="true">
      <canvas ref={ref} />
    </div>
  )
}
