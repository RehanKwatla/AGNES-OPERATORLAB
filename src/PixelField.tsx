import { useEffect, useRef } from 'react'

type Variant = 'hero' | 'band'

/* 8x8 ordered dither matrix, normalised to 0..1 */
const BAYER = [
  0, 32, 8, 40, 2, 34, 10, 42,
  48, 16, 56, 24, 50, 18, 58, 26,
  12, 44, 4, 36, 14, 46, 6, 38,
  60, 28, 52, 20, 62, 30, 54, 22,
  3, 35, 11, 43, 1, 33, 9, 41,
  51, 19, 59, 27, 49, 17, 57, 25,
  15, 47, 7, 39, 13, 45, 5, 37,
  63, 31, 55, 23, 61, 29, 53, 21
].map(v => v / 64)

function hash2(ix: number, iy: number) {
  let n = Math.imul(ix, 374761393) + Math.imul(iy, 668265263)
  n = Math.imul(n ^ (n >>> 13), 1274126177)
  return ((n ^ (n >>> 16)) >>> 0) / 4294967295
}

function noise(x: number, y: number) {
  const x0 = Math.floor(x)
  const y0 = Math.floor(y)
  const fx = x - x0
  const fy = y - y0
  const ux = fx * fx * (3 - 2 * fx)
  const uy = fy * fy * (3 - 2 * fy)
  const a = hash2(x0, y0)
  const b = hash2(x0 + 1, y0)
  const c = hash2(x0, y0 + 1)
  const d = hash2(x0 + 1, y0 + 1)
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy
}

/* Soft cloud masses, composed to match the reference: a bright mass in the
   top-right corner, a bright mass in the bottom-left corner, a tall band down
   the left edge, and a lighter patch on the mid-right. */
const BLOBS: Record<Variant, { x: number; y: number; r: number; sx: number; sy: number; p: number }[]> = {
  hero: [
    { x: 0.92, y: 0.07, r: 0.22, sx: 0.5, sy: 0.42, p: 0.4 },
    { x: 0.03, y: 0.92, r: 0.22, sx: 0.44, sy: 0.6, p: 1.9 },
    { x: 0.0, y: 0.5, r: 0.16, sx: 0.6, sy: 0.32, p: 2.7 },
    { x: 0.79, y: 0.26, r: 0.14, sx: 0.38, sy: 0.5, p: 3.4 }
  ],
  band: [
    { x: 0.12, y: 0.42, r: 0.26, sx: 0.44, sy: 0.38, p: 0.3 },
    { x: 0.88, y: 0.64, r: 0.24, sx: 0.4, sy: 0.52, p: 1.6 }
  ]
}

/**
 * Cobalt pixel-cloud atmosphere.
 *
 * Matches the reference technique: a low-resolution, transparent canvas of white
 * dither cells drawn over the section's cobalt surface and upscaled with
 * `image-rendering: pixelated`. Only white + alpha is written (soft alpha),
 * so the cobalt tone comes from the section background behind
 * it. Large clouds drift and morph slowly, faint horizontal dash clusters fade
 * in and out, and the whole field shifts with the pointer.
 */
export function PixelField({ variant = 'hero' }: { variant?: Variant }) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = ref.current
    const parent = canvas?.parentElement
    if (!canvas || !parent) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const cell = 2
    const blobs = BLOBS[variant]

    let running = true
    let frame = 0
    let tx = 0
    let ty = 0
    let cx = 0
    let cy = 0
    let hasPointer = false
    let image = ctx.createImageData(1, 1)
    let grain = new Float32Array(1)
    let gw = 1
    let gh = 1

    const resize = () => {
      const cols = Math.max(8, Math.floor(parent.clientWidth / cell))
      const rows = Math.max(8, Math.floor(parent.clientHeight / cell))
      if (canvas.width !== cols || canvas.height !== rows) {
        canvas.width = cols
        canvas.height = rows
        image = ctx.createImageData(cols, rows)
        gw = Math.ceil(cols / 2)
        gh = Math.ceil(rows / 2)
        grain = new Float32Array(gw * gh)
      }
    }

    const onMove = (event: PointerEvent) => {
      const bounds = parent.getBoundingClientRect()
      tx = (event.clientX - bounds.left) / bounds.width - 0.5
      ty = (event.clientY - bounds.top) / bounds.height - 0.5
      hasPointer = true
      if (reduce) {
        cx = tx
        cy = ty
        draw(performance.now())
      }
    }
    const onLeave = () => {
      tx = 0
      ty = 0
      hasPointer = false
      if (reduce) {
        cx = 0
        cy = 0
        draw(performance.now())
      }
    }
    parent.addEventListener('pointermove', onMove)
    parent.addEventListener('pointerleave', onLeave)
    const observer = new ResizeObserver(resize)
    observer.observe(parent)
    resize()

    const draw = (now: number) => {
      if (!running) return
      const cols = canvas.width
      const rows = canvas.height
      const data = image.data
      const t = reduce ? 0.6 : now * 0.00006
      if (!reduce) {
        cx += (tx - cx) * 0.28
        cy += (ty - cy) * 0.28
      }
      const ox = cx * 24
      const oy = cy * 18
      const centers = blobs.map(blob => {
        const radius = blob.r * 0.64 * Math.max(cols, rows)
        return {
          x: (blob.x + Math.sin(t * blob.sx + blob.p) * 0.05) * cols + ox,
          y: (blob.y + Math.cos(t * blob.sy + blob.p) * 0.05) * rows + oy,
          r2: radius * radius
        }
      })
      const cursorX = (0.5 + cx) * cols
      const cursorY = (0.5 + cy) * rows
      const cursorRadius = Math.max(cols, rows) * 0.13
      const cursorRadius2 = cursorRadius * cursorRadius
      const cursorStrength = hasPointer ? Math.min(1, 0.55 + Math.hypot(cx, cy) * 1.3) : 0

      /* coarse grain field: one noise pair per 2x2 cell block */
      for (let gy = 0; gy < gh; gy++) {
        const nsy = (gy << 1) * 0.05 - t * 1.4
        const rowBase = gy * gw
        for (let gx = 0; gx < gw; gx++) {
          const nsx = (gx << 1) * 0.05 + t * 1.0
          grain[rowBase + gx] = noise(nsx, nsy) * 0.62 + noise(nsx * 2.2 + 9, nsy * 2.2 + 3) * 0.38
        }
      }

      const dashScroll = reduce ? 0 : Math.floor(now * 0.02)
      const dashA = 0.45 + 0.45 * Math.sin(t * 3.1)
      const dashB = 0.45 + 0.45 * Math.sin(t * 2.3 + 1.7)

      for (let y = 0; y < rows; y++) {
        const grow = (y >> 1) * gw
        const rowMod = y % 6
        const dashStrength = rowMod === 1 ? dashA : rowMod === 3 ? dashB : 0
        for (let x = 0; x < cols; x++) {
          let cloud = 0
          for (let i = 0; i < centers.length; i++) {
            const dx = x - centers[i].x
            const dy = y - centers[i].y
            cloud += Math.exp(-(dx * dx + dy * dy) / centers[i].r2)
          }
          const cdx = x - cursorX
          const cdy = y - cursorY
          const cursorCloud = Math.exp(-(cdx * cdx + cdy * cdy) / cursorRadius2) * cursorStrength
          const g = grain[grow + (x >> 1)]
          const centralDistance = Math.hypot((x / cols - 0.5) / 0.38, (y / rows - 0.43) / 0.32)
          const focalWeight = variant === 'hero' ? 0.48 + 0.52 * Math.min(1, centralDistance) : 1
          const signal = (cloud * 0.4 + g * 0.1) * focalWeight + cursorCloud * 0.68
          const bay = BAYER[((y & 7) << 3) + (x & 7)]
          let a = (signal - bay * 1.2) * 40
          if (dashStrength > 0 && cloud + g > 0.5 && (x + dashScroll) % 32 < 9) {
            a += 6 * dashStrength
          }
          if (a < 0) a = 0
          else if (a > 36) a = 36
          const i = (y * cols + x) * 4
          data[i] = 255
          data[i + 1] = 255
          data[i + 2] = 255
          data[i + 3] = a
        }
      }

      ctx.putImageData(image, 0, 0)
      if (!reduce) frame = window.requestAnimationFrame(draw)
    }

    /* Paint one frame immediately so the field is visible before the first
       animation frame, and while the tab is backgrounded (rAF is paused). */
    draw(performance.now())

    return () => {
      running = false
      window.cancelAnimationFrame(frame)
      observer.disconnect()
      parent.removeEventListener('pointermove', onMove)
      parent.removeEventListener('pointerleave', onLeave)
    }
  }, [variant])

  return <canvas ref={ref} className="lp-pixel-field" aria-hidden="true" />
}
