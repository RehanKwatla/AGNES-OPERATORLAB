import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { ArrowLeft, ArrowRight, X } from 'lucide-react'
import { ONBOARDING_TOUR_STEPS, type TourStep } from './tourConfig'

const SPOTLIGHT_PAD = 8
const VIEWPORT_MARGIN = 16
const TOPBAR_CLEARANCE = 64
const MOBILE_BREAKPOINT = 720
const TARGET_WAIT_TIMEOUT_MS = 1200

interface Rect {
  top: number
  left: number
  width: number
  height: number
}

export interface OnboardingTourProps {
  isOpen: boolean
  stepIndex: number
  isDemoMode: boolean
  reducedMotion?: boolean
  onNext: () => void
  onBack: () => void
  onSkip: () => void
  onFinish: () => void
}

function findTarget(step: TourStep): HTMLElement | null {
  for (const selector of step.selectors) {
    const candidate = document.querySelector(selector)
    if (candidate instanceof HTMLElement) {
      const box = candidate.getBoundingClientRect()
      if (box.width > 0 && box.height > 0) return candidate
    }
  }
  return null
}

function computeTooltipStyle(
  targetRect: Rect | null,
  tooltipSize: { width: number; height: number },
  preferred: TourStep['placement'],
  isMobile: boolean,
): CSSProperties {
  if (isMobile) {
    return {}
  }

  const vw = window.innerWidth
  const vh = window.innerHeight
  const width = Math.min(tooltipSize.width || 352, vw - VIEWPORT_MARGIN * 2)
  const height = Math.min(tooltipSize.height || 210, vh - VIEWPORT_MARGIN * 2)

  // Graceful fallback: center compact card when target is unavailable.
  if (!targetRect) {
    return {
      top: Math.max(TOPBAR_CLEARANCE, Math.round((vh - height) / 2)),
      left: Math.round((vw - width) / 2),
      width,
    }
  }

  const gap = 14
  const boxTop = targetRect.top
  const boxLeft = targetRect.left
  const boxBottom = targetRect.top + targetRect.height
  const boxRight = targetRect.left + targetRect.width

  const clampLeft = (value: number) =>
    Math.min(Math.max(value, VIEWPORT_MARGIN), Math.max(VIEWPORT_MARGIN, vw - width - VIEWPORT_MARGIN))
  const clampTop = (value: number) =>
    Math.min(Math.max(value, TOPBAR_CLEARANCE), Math.max(TOPBAR_CLEARANCE, vh - height - VIEWPORT_MARGIN))

  const spaceBelow = vh - boxBottom - VIEWPORT_MARGIN
  const spaceAbove = boxTop - TOPBAR_CLEARANCE
  const spaceRight = vw - boxRight - VIEWPORT_MARGIN
  const spaceLeft = boxLeft - VIEWPORT_MARGIN

  const tryPlace = (side: TourStep['placement']): CSSProperties | null => {
    if (side === 'bottom' && spaceBelow >= height + gap) {
      return {
        top: Math.round(boxBottom + gap),
        left: clampLeft(boxLeft),
        width,
      }
    }
    if (side === 'top' && spaceAbove >= height + gap) {
      return {
        top: Math.round(boxTop - height - gap),
        left: clampLeft(boxLeft),
        width,
      }
    }
    if (side === 'right' && spaceRight >= width + gap) {
      return {
        top: clampTop(boxTop),
        left: Math.round(boxRight + gap),
        width,
      }
    }
    if (side === 'left' && spaceLeft >= width + gap) {
      return {
        top: clampTop(boxTop),
        left: Math.round(boxLeft - width - gap),
        width,
      }
    }
    return null
  }

  const order: TourStep['placement'][] = [
    preferred,
    'bottom',
    'top',
    'right',
    'left',
  ].filter((value, idx, arr) => arr.indexOf(value) === idx) as TourStep['placement'][]

  for (const side of order) {
    const placed = tryPlace(side)
    if (placed) return placed
  }

  // Tall/full-width section fallback: dock cleanly in the bottom-right corner
  // so the highlighted content stays visible above and to the left.
  return {
    top: Math.max(TOPBAR_CLEARANCE, vh - height - VIEWPORT_MARGIN - 8),
    left: Math.max(VIEWPORT_MARGIN, vw - width - VIEWPORT_MARGIN - 8),
    width,
  }
}

export function OnboardingTour({
  isOpen,
  stepIndex,
  isDemoMode,
  reducedMotion = false,
  onNext,
  onBack,
  onSkip,
  onFinish,
}: OnboardingTourProps) {
  const step = ONBOARDING_TOUR_STEPS[stepIndex]
  const totalSteps = ONBOARDING_TOUR_STEPS.length
  const isFirst = stepIndex === 0
  const isLast = stepIndex === totalSteps - 1

  const [targetRect, setTargetRect] = useState<Rect | null>(null)
  const [targetMissing, setTargetMissing] = useState(false)
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth <= MOBILE_BREAKPOINT : false,
  )
  const [tooltipSize, setTooltipSize] = useState({ width: 352, height: 220 })

  const tooltipRef = useRef<HTMLDivElement>(null)
  const targetElRef = useRef<HTMLElement | null>(null)
  const restoreFocusRef = useRef<HTMLElement | null>(null)
  const scrolledStepRef = useRef<string | null>(null)

  const prefersReducedMotion =
    reducedMotion ||
    (typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)

  // Save/restore focus when the tour opens and closes.
  useEffect(() => {
    if (isOpen) {
      if (document.activeElement instanceof HTMLElement) {
        restoreFocusRef.current = document.activeElement
      }
      const id = window.setTimeout(() => {
        tooltipRef.current?.focus({ preventScroll: true })
      }, 20)
      return () => window.clearTimeout(id)
    }
    scrolledStepRef.current = null
    if (restoreFocusRef.current && document.body.contains(restoreFocusRef.current)) {
      restoreFocusRef.current.focus({ preventScroll: true })
    }
    restoreFocusRef.current = null
  }, [isOpen])

  const measureElement = useCallback((el: HTMLElement | null) => {
    if (!el || !document.body.contains(el)) {
      setTargetRect(null)
      return
    }
    const rect = el.getBoundingClientRect()
    if (rect.width <= 0 || rect.height <= 0) {
      setTargetRect(null)
      return
    }
    setTargetRect({
      top: Math.max(0, rect.top - SPOTLIGHT_PAD),
      left: Math.max(0, rect.left - SPOTLIGHT_PAD),
      width: Math.min(window.innerWidth, rect.width + SPOTLIGHT_PAD * 2),
      height: Math.min(window.innerHeight * 2, rect.height + SPOTLIGHT_PAD * 2),
    })
  }, [])

  // Wait for the step target element to render, smoothly scroll it into view,
  // and keep the spotlight aligned across resizes and scrolls.
  useEffect(() => {
    if (!isOpen || !step) return

    let active = true
    let resizeObserver: ResizeObserver | null = null
    let mutationObserver: MutationObserver | null = null
    let waitTimer: number | null = null
    let rafId: number | null = null

    setTargetMissing(false)
    targetElRef.current = null
    setTargetRect(null)

    const attachToElement = (el: HTMLElement) => {
      if (!active) return
      targetElRef.current = el

      if (scrolledStepRef.current !== step.id) {
        scrolledStepRef.current = step.id
        const rect = el.getBoundingClientRect()
        const needsScroll = rect.top < TOPBAR_CLEARANCE || rect.bottom > window.innerHeight - 40
        if (needsScroll) {
          const topTarget = Math.max(0, window.scrollY + rect.top - TOPBAR_CLEARANCE - 16)
          window.scrollTo({
            top: topTarget,
            behavior: prefersReducedMotion ? 'auto' : 'smooth',
          })
        }
      }

      measureElement(el)
      rafId = window.requestAnimationFrame(() => measureElement(el))

      if (typeof ResizeObserver !== 'undefined') {
        resizeObserver = new ResizeObserver(() => measureElement(el))
        resizeObserver.observe(el)
      }
    }

    const attemptLocate = () => {
      const found = findTarget(step)
      if (found) {
        mutationObserver?.disconnect()
        mutationObserver = null
        if (waitTimer !== null) {
          window.clearTimeout(waitTimer)
          waitTimer = null
        }
        attachToElement(found)
        return true
      }
      return false
    }

    if (!attemptLocate()) {
      mutationObserver = new MutationObserver(() => {
        attemptLocate()
      })
      mutationObserver.observe(document.body, { childList: true, subtree: true })

      waitTimer = window.setTimeout(() => {
        if (!active) return
        mutationObserver?.disconnect()
        mutationObserver = null
        if (!attemptLocate()) {
          setTargetMissing(true)
          setTargetRect(null)
        }
      }, TARGET_WAIT_TIMEOUT_MS)
    }

    const handleViewportChange = () => {
      setIsMobile(window.innerWidth <= MOBILE_BREAKPOINT)
      if (targetElRef.current && document.body.contains(targetElRef.current)) {
        measureElement(targetElRef.current)
      } else {
        const reFound = findTarget(step)
        targetElRef.current = reFound
        measureElement(reFound)
      }
    }

    window.addEventListener('resize', handleViewportChange)
    window.addEventListener('scroll', handleViewportChange, true)

    return () => {
      active = false
      if (waitTimer !== null) window.clearTimeout(waitTimer)
      if (rafId !== null) window.cancelAnimationFrame(rafId)
      resizeObserver?.disconnect()
      mutationObserver?.disconnect()
      window.removeEventListener('resize', handleViewportChange)
      window.removeEventListener('scroll', handleViewportChange, true)
    }
  }, [isOpen, step, measureElement, prefersReducedMotion])

  // Measure rendered tooltip height/width for accurate edge clamping.
  useLayoutEffect(() => {
    if (!isOpen || !tooltipRef.current) return
    const rect = tooltipRef.current.getBoundingClientRect()
    if (rect.width > 0 && rect.height > 0) {
      setTooltipSize(prev =>
        Math.abs(prev.width - rect.width) > 1 || Math.abs(prev.height - rect.height) > 1
          ? { width: rect.width, height: rect.height }
          : prev,
      )
    }
  }, [isOpen, stepIndex, isMobile, targetRect])

  // Keyboard navigation: Escape skips, ArrowLeft goes Back, ArrowRight advances.
  useEffect(() => {
    if (!isOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onSkip()
        return
      }
      const target = event.target as HTMLElement | null
      const isEditing =
        target?.tagName === 'INPUT' ||
        target?.tagName === 'TEXTAREA' ||
        target?.tagName === 'SELECT' ||
        target?.isContentEditable
      if (isEditing) return

      if (event.key === 'ArrowRight') {
        event.preventDefault()
        if (isLast) onFinish()
        else onNext()
      } else if (event.key === 'ArrowLeft' && !isFirst) {
        event.preventDefault()
        onBack()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isOpen, isFirst, isLast, onBack, onFinish, onNext, onSkip])

  if (!isOpen || !step) return null

  const tooltipStyle = computeTooltipStyle(targetRect, tooltipSize, step.placement, isMobile)

  // Clamp spotlight rectangle to viewport for clean SVG cutout rendering.
  const vw = typeof window !== 'undefined' ? window.innerWidth : 1280
  const vh = typeof window !== 'undefined' ? window.innerHeight : 720
  const clippedRect = targetRect
    ? {
        x: Math.max(0, targetRect.left),
        y: Math.max(0, targetRect.top),
        width: Math.max(0, Math.min(vw, targetRect.left + targetRect.width) - Math.max(0, targetRect.left)),
        height: Math.max(0, Math.min(vh, targetRect.top + targetRect.height) - Math.max(0, targetRect.top)),
      }
    : null
  const hasVisibleCutout = Boolean(clippedRect && clippedRect.width > 8 && clippedRect.height > 8)

  return (
    <div className={`tour-root ${isMobile ? 'tour-mobile' : ''}`} data-tour-active={step.id}>
      {/* SVG evenodd overlay dims surrounding UI without obscuring the target */}
      <svg className="tour-overlay" viewBox={`0 0 ${vw} ${vh}`} preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <mask id="operatorlab-tour-mask">
            <rect x="0" y="0" width={vw} height={vh} fill="white" />
            {hasVisibleCutout && clippedRect && (
              <rect
                x={clippedRect.x}
                y={clippedRect.y}
                width={clippedRect.width}
                height={clippedRect.height}
                fill="black"
              />
            )}
          </mask>
        </defs>
        <rect
          x="0"
          y="0"
          width={vw}
          height={vh}
          fill="rgba(9, 10, 14, 0.54)"
          mask="url(#operatorlab-tour-mask)"
        />
      </svg>

      {hasVisibleCutout && clippedRect && (
        <div
          className="tour-spotlight-ring"
          aria-hidden="true"
          style={{
            top: clippedRect.y,
            left: clippedRect.x,
            width: clippedRect.width,
            height: clippedRect.height,
          }}
        />
      )}

      <div
        ref={tooltipRef}
        className={`tour-tooltip ${isMobile ? 'tour-tooltip-mobile' : ''}`}
        role="dialog"
        aria-modal="false"
        aria-labelledby="tour-step-title"
        aria-describedby="tour-step-description"
        tabIndex={-1}
        style={tooltipStyle}
      >
        <div className="tour-tooltip-head">
          <div className="tour-meta">
            <span className="tour-pixel" aria-hidden="true" />
            <span className="tour-progress">
              Step {stepIndex + 1} of {totalSteps}
            </span>
            <span className="tour-sep" aria-hidden="true">·</span>
            <span className="tour-section">{step.sectionLabel}</span>
            {isDemoMode && <span className="tour-demo-tag">DEMO</span>}
          </div>
          <button
            type="button"
            className="tour-close"
            aria-label="Skip tour"
            onClick={onSkip}
          >
            <X size={14} />
          </button>
        </div>

        <h3 id="tour-step-title" className="tour-title">
          {step.title}
        </h3>
        <p id="tour-step-description" className="tour-description">
          {step.description}
        </p>

        {targetMissing && (
          <p className="tour-fallback-note" role="status">
            Showing guidance without highlighting — this section is currently unavailable.
          </p>
        )}

        <div className="tour-step-dots" aria-hidden="true">
          {ONBOARDING_TOUR_STEPS.map((item, idx) => (
            <span
              key={item.id}
              className={`tour-dot ${idx === stepIndex ? 'active' : idx < stepIndex ? 'done' : ''}`}
            />
          ))}
        </div>

        <div className="tour-actions">
          <button
            type="button"
            className="tour-skip-btn"
            onClick={onSkip}
          >
            Skip tour
          </button>
          <div className="tour-nav-btns">
            <button
              type="button"
              className="button button-secondary tour-btn"
              disabled={isFirst}
              onClick={onBack}
            >
              <ArrowLeft size={13} />
              Back
            </button>
            {isLast ? (
              <button
                type="button"
                className="button button-primary tour-btn"
                onClick={onFinish}
              >
                {step.nextLabel ?? 'Finish'}
                <ArrowRight size={13} />
              </button>
            ) : (
              <button
                type="button"
                className="button button-primary tour-btn"
                onClick={onNext}
              >
                Next
                <ArrowRight size={13} />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
