import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, ApiError, type Content } from '../api'
import { ProcessingStatus } from '../components/ProcessingStatus'
import { SearchPanel } from '../components/SearchPanel'
import { UrlForm } from '../components/UrlForm'
import { VideoCard } from '../components/VideoCard'
import { YouTubePlayer, type PlayerHandle } from '../components/YouTubePlayer'
import { useContentStatus } from '../hooks/useContentStatus'

export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const videoParam = params.get('v')
  const startAt = Number(params.get('t')) || 0

  const [content, setContent] = useState<Content | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const player = useRef<PlayerHandle>(null)

  const status = useContentStatus(content?.id, content?.status)

  // Open the video named in the URL (?v=...): page reloads and links from History.
  useEffect(() => {
    if (!videoParam || content?.id === videoParam) return
    let cancelled = false
    setBusy(true)
    api
      .getContent(videoParam)
      .then((c) => !cancelled && (setContent(c), setError(null)))
      .catch((e: unknown) => {
        if (cancelled) return
        setContent(null)
        setError(e instanceof ApiError && e.status === 404 ? 'This video has not been processed yet.' : (e as Error).message)
      })
      .finally(() => !cancelled && setBusy(false))
    return () => {
      cancelled = true
    }
  }, [videoParam, content?.id])

  async function open(url: string) {
    setBusy(true)
    setError(null)
    try {
      const c = await api.processContent(url)
      setContent(c)
      setParams({ v: c.id })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function retry() {
    if (content) await open(content.url)
  }

  return (
    <div className="search-page">
      <UrlForm busy={busy} error={error} onSubmit={open} />

      {content && status && (
        <>
          <VideoCard content={content} status={status} />
          {status === 'ready' ? (
            // Keyed by video: switching videos starts with a fresh player and empty results.
            <div className="workspace" key={content.id}>
              <YouTubePlayer ref={player} videoId={content.id} startAt={startAt} />
              <SearchPanel contentId={content.id} onSeek={(s) => player.current?.seekTo(s)} />
            </div>
          ) : (
            <ProcessingStatus status={status} retrying={busy} onRetry={retry} />
          )}
        </>
      )}
    </div>
  )
}
