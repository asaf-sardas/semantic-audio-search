import { useEffect, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { api, formatTime, type HistoryItem } from '../api'
import { useAuth } from '../auth'

export function HistoryPage() {
  const { user } = useAuth()
  const [items, setItems] = useState<HistoryItem[] | null>(null)
  const [titles, setTitles] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!user) return
    let cancelled = false
    api
      .getHistory(user.id)
      .then(async (history) => {
        if (cancelled) return
        setItems(history)
        // One metadata request per distinct video, for the titles.
        const ids = [...new Set(history.map((h) => h.content_id))]
        const contents = await Promise.allSettled(ids.map((id) => api.getContent(id)))
        if (cancelled) return
        const found: Record<string, string> = {}
        contents.forEach((c) => {
          if (c.status === 'fulfilled') found[c.value.id] = c.value.title
        })
        setTitles(found)
      })
      .catch((e: unknown) => !cancelled && setError((e as Error).message))
    return () => {
      cancelled = true
    }
  }, [user])

  if (!user) return <Navigate to="/login" replace state={{ from: '/history' }} />

  async function remove(id: string) {
    try {
      await api.deleteHistoryItem(user!.id, id)
      setItems((current) => current?.filter((i) => i.id !== id) ?? null)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function clearAll() {
    if (!window.confirm('Delete your whole search history?')) return
    try {
      await api.clearHistory(user!.id)
      setItems([])
    } catch (e) {
      setError((e as Error).message)
    }
  }

  return (
    <div className="history-page">
      <div className="page-head">
        <h1>Search history</h1>
        {items && items.length > 0 && (
          <button className="secondary" onClick={clearAll}>
            Clear all
          </button>
        )}
      </div>

      {error && <p className="error">{error}</p>}
      {!items && !error && <p className="hint">Loading…</p>}
      {items && items.length === 0 && <p className="empty">No searches yet. Searches you make while logged in show up here.</p>}

      <ul className="history">
        {items?.map((item) => (
          <li key={item.id} className="card history-item">
            <div className="history-head">
              <div>
                <p className="history-query">“{item.search_query}”</p>
                <p className="meta">
                  <Link to={`/?v=${encodeURIComponent(item.content_id)}`}>{titles[item.content_id] ?? item.content_id}</Link>
                  <span>{new Date(item.searched_at).toLocaleString()}</span>
                </p>
              </div>
              <button className="secondary" aria-label={`Delete search ${item.search_query}`} onClick={() => remove(item.id)}>
                Delete
              </button>
            </div>
            {item.results.length === 0 ? (
              <p className="hint">No matching moment was found.</p>
            ) : (
              <div className="chips">
                {item.results.map((r) => (
                  <Link
                    key={`${r.start_time}-${r.end_time}`}
                    className="time-chip"
                    to={`/?v=${encodeURIComponent(item.content_id)}&t=${Math.floor(r.start_time)}`}
                    title={r.text}
                  >
                    ▶ {formatTime(r.start_time)}–{formatTime(r.end_time)}
                  </Link>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
