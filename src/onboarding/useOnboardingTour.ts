import { useCallback, useEffect, useRef, useState } from 'react'
import {
  DEMO_TOUR_STORAGE_KEY,
  ONBOARDING_TOUR_STEPS,
  userTourStorageKey,
  type OnboardingTourStatus,
  type TourPage,
} from './tourConfig'

function readStoredStatus(key: string): OnboardingTourStatus | null {
  try {
    const raw = window.localStorage.getItem(key)
    if (raw === 'pending' || raw === 'completed' || raw === 'dismissed') return raw
  } catch {
    // Storage may be unavailable in restricted browsing modes.
  }
  return null
}

function writeStoredStatus(key: string, status: OnboardingTourStatus): void {
  try {
    window.localStorage.setItem(key, status)
  } catch {
    // Storage may be unavailable in restricted browsing modes.
  }
}

export interface UseOnboardingTourOptions {
  /** Whether the user is inside the authenticated workspace shell (not Landing). */
  inWorkspace: boolean
  /** Current session token (null when signed out). */
  token: string | null
  /** Unique authenticated user ID (null in demo mode or before profile loads). */
  userId: string | null
  /** True when running in the local offline demo session. */
  isDemoMode: boolean
  /** Whether settings/profile have finished loading for the current session. */
  settingsLoaded: boolean
  /** Server-persisted onboarding tour status, if returned by the backend. */
  serverStatus: OnboardingTourStatus | undefined
  /** True when this session began with a brand-new registration in the current browser tab. */
  justRegistered: boolean
  /** Persist a status update (live API in auth mode, demo-only storage in demo mode). */
  onPersistStatus: (status: OnboardingTourStatus) => Promise<void> | void
  /** Navigate the app shell to a tour step's workspace page. */
  onNavigate: (page: TourPage) => void
  /** Display a short confirmation toast. */
  notify: (message: string) => void
  /** Acknowledge that justRegistered has been consumed for auto-launch. */
  onConsumeJustRegistered: () => void
}

export interface OnboardingTourController {
  isOpen: boolean
  stepIndex: number
  totalSteps: number
  status: OnboardingTourStatus | null
  startTour: () => void
  restartTour: () => void
  nextStep: () => void
  prevStep: () => void
  skipTour: () => void
  finishTour: () => void
}

export function useOnboardingTour({
  inWorkspace,
  token,
  userId,
  isDemoMode,
  settingsLoaded,
  serverStatus,
  justRegistered,
  onPersistStatus,
  onNavigate,
  notify,
  onConsumeJustRegistered,
}: UseOnboardingTourOptions): OnboardingTourController {
  const [isOpen, setIsOpen] = useState(false)
  const [stepIndex, setStepIndex] = useState(0)
  const [localStatus, setLocalStatus] = useState<OnboardingTourStatus | null>(null)
  const evaluatedSessionRef = useRef<string | null>(null)
  const totalSteps = ONBOARDING_TOUR_STEPS.length

  const storageKey = isDemoMode
    ? DEMO_TOUR_STORAGE_KEY
    : userId
      ? userTourStorageKey(userId)
      : null

  // Reset open state and evaluation guard when signing out or switching accounts.
  useEffect(() => {
    if (!token) {
      setIsOpen(false)
      setStepIndex(0)
      setLocalStatus(null)
      evaluatedSessionRef.current = null
    }
  }, [token])

  // Sync displayed status when the active user or server status updates.
  useEffect(() => {
    if (!token) return
    if (isDemoMode) {
      setLocalStatus(readStoredStatus(DEMO_TOUR_STORAGE_KEY) ?? 'pending')
      return
    }
    if (!userId) return
    const cached = readStoredStatus(userTourStorageKey(userId))
    if (cached === 'completed' || cached === 'dismissed') {
      setLocalStatus(cached)
      return
    }
    if (serverStatus === 'completed' || serverStatus === 'dismissed') {
      writeStoredStatus(userTourStorageKey(userId), serverStatus)
      setLocalStatus(serverStatus)
      return
    }
    if (serverStatus === 'pending' || justRegistered) {
      setLocalStatus('pending')
      return
    }
    if (settingsLoaded) {
      setLocalStatus('completed')
    }
  }, [token, isDemoMode, userId, serverStatus, settingsLoaded, justRegistered])

  // Auto-launch once per session for first-time authenticated users and first-time demo sessions.
  useEffect(() => {
    if (!token || !inWorkspace || !settingsLoaded) return
    const sessionKey = isDemoMode ? 'demo' : userId ? `user:${userId}` : null
    if (!sessionKey || evaluatedSessionRef.current === sessionKey) return

    if (isDemoMode) {
      const demoStored = readStoredStatus(DEMO_TOUR_STORAGE_KEY)
      evaluatedSessionRef.current = sessionKey
      if (demoStored === 'completed' || demoStored === 'dismissed') {
        setLocalStatus(demoStored)
        return
      }
      setLocalStatus('pending')
      setStepIndex(0)
      setIsOpen(true)
      onNavigate(ONBOARDING_TOUR_STEPS[0].page)
      return
    }

    if (!userId) return
    const cached = readStoredStatus(userTourStorageKey(userId))
    evaluatedSessionRef.current = sessionKey

    if (cached === 'completed' || cached === 'dismissed') {
      setLocalStatus(cached)
      if (justRegistered) onConsumeJustRegistered()
      return
    }
    if (serverStatus === 'completed' || serverStatus === 'dismissed') {
      writeStoredStatus(userTourStorageKey(userId), serverStatus)
      setLocalStatus(serverStatus)
      if (justRegistered) onConsumeJustRegistered()
      return
    }

    // Launch only when explicitly pending on the server or right after registration.
    // Accounts on an unmigrated backend without onboarding_tour_status are treated
    // as existing returning users unless they just registered in this session.
    const shouldAutoLaunch = serverStatus === 'pending' || justRegistered
    if (shouldAutoLaunch) {
      if (justRegistered) onConsumeJustRegistered()
      setLocalStatus('pending')
      setStepIndex(0)
      setIsOpen(true)
      onNavigate(ONBOARDING_TOUR_STEPS[0].page)
    }
  }, [
    token,
    inWorkspace,
    settingsLoaded,
    isDemoMode,
    userId,
    serverStatus,
    justRegistered,
    onNavigate,
    onConsumeJustRegistered,
  ])

  const commitStatus = useCallback(
    (next: OnboardingTourStatus) => {
      if (storageKey) {
        writeStoredStatus(storageKey, next)
      }
      setLocalStatus(next)
      void onPersistStatus(next)
    },
    [storageKey, onPersistStatus],
  )

  const openAtStart = useCallback(() => {
    setStepIndex(0)
    setIsOpen(true)
    onNavigate(ONBOARDING_TOUR_STEPS[0].page)
  }, [onNavigate])

  const startTour = useCallback(() => {
    openAtStart()
  }, [openAtStart])

  const restartTour = useCallback(() => {
    openAtStart()
  }, [openAtStart])

  const nextStep = useCallback(() => {
    setStepIndex(current => {
      const next = Math.min(current + 1, totalSteps - 1)
      if (next !== current) {
        onNavigate(ONBOARDING_TOUR_STEPS[next].page)
      }
      return next
    })
  }, [onNavigate, totalSteps])

  const prevStep = useCallback(() => {
    setStepIndex(current => {
      const prev = Math.max(current - 1, 0)
      if (prev !== current) {
        onNavigate(ONBOARDING_TOUR_STEPS[prev].page)
      }
      return prev
    })
  }, [onNavigate])

  const skipTour = useCallback(() => {
    setIsOpen(false)
    commitStatus('dismissed')
    notify('Tour skipped — restart anytime from Help or Settings')
  }, [commitStatus, notify])

  const finishTour = useCallback(() => {
    setIsOpen(false)
    commitStatus('completed')
    onNavigate(ONBOARDING_TOUR_STEPS[0].page)
    notify('Tour complete — ready to optimize')
  }, [commitStatus, notify, onNavigate])

  return {
    isOpen,
    stepIndex,
    totalSteps,
    status: localStatus,
    startTour,
    restartTour,
    nextStep,
    prevStep,
    skipTour,
    finishTour,
  }
}
