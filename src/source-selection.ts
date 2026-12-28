import type { Source } from './api/client'

// Experiment sources are returned in creation order.
export function latestBaseline(sources: Source[]): Source | undefined {
  return [...sources].reverse().find(source => source.role === 'baseline')
}

export function currentSuggestion(sources: Source[]): Source | undefined {
  for (let i = sources.length - 1; i >= 0; i--) {
    if (sources[i].role === 'baseline') return undefined
    if (sources[i].role === 'suggestion') return sources[i]
  }
  return undefined
}
