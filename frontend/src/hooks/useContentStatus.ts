import { useEffect, useState } from 'react'
import { api, type ContentStatus } from '../api'

export const FINAL_STATUSES: ContentStatus[] = ['ready', 'failed']

/**
 * Live status of a content item. While it is still processing, listens to the backend's
 * Server-Sent Events stream (/content/{id}/events), which pushes every change and closes
 * on ready/failed. No polling.
 */
export function useContentStatus(id: string | undefined, initial: ContentStatus | undefined) {
  const [state, setState] = useState({ id, initial, status: initial })

  // New content or a new starting status (e.g. after Retry): start over from it.
  if (state.id !== id || state.initial !== initial) {
    setState({ id, initial, status: initial })
  }

  const status = state.id === id && state.initial === initial ? state.status : initial

  useEffect(() => {
    if (!id || !initial || FINAL_STATUSES.includes(initial)) return

    const source = new EventSource(api.statusEventsUrl(id))
    source.addEventListener('status', (event) => {
      const next = (JSON.parse((event as MessageEvent).data) as { status: ContentStatus }).status
      setState((s) => (s.id === id ? { ...s, status: next } : s))
      if (FINAL_STATUSES.includes(next)) source.close()
    })
    return () => source.close()
  }, [id, initial])

  return status
}
