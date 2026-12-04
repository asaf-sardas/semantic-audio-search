import { useState, type FormEvent } from 'react'
import { api, formatTime, type SearchResult } from '../api'
import { useAuth } from '../auth'

interface Props {
  contentId: string
  onSeek: (seconds: number) => void
}

export function SearchPanel({ contentId, onSeek }: Props) {
  const { user } = useAuth()
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(5)
  const [results, setResults] = useState<SearchResult[] | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const response = await api.search(contentId, query.trim(), topK, user?.id)
      setResults(response.results)
    } catch (e) {
      setError((e as Error).message)
      setResults(null)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card search-panel">
      <form onSubmit={submit}>
        <label htmlFor="query">Ask about this video</label>
        <div className="row">
          <input
            id="query"
            type="text"
            placeholder="e.g. What did the study find?"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <select aria-label="Number of results" value={topK} onChange={(e) => setTopK(Number(e.target.value))}>
            {[3, 5, 10].map((n) => (
              <option key={n} value={n}>
                {n} results
              </option>
            ))}
          </select>
          <button type="submit" disabled={loading || query.trim().length < 3}>
            {loading ? 'Searching…' : 'Search'}
          </button>
        </div>
        {!user && <p className="hint">Log in to save your searches to history.</p>}
      </form>

      {error && <p className="error">{error}</p>}
      {results && results.length === 0 && (
        <p className="empty">No matching moment in this video. Try asking differently.</p>
      )}
      {results && results.length > 0 && <ResultList results={results} onSeek={onSeek} />}
    </div>
  )
}

export function ResultList({ results, onSeek }: { results: SearchResult[]; onSeek: (seconds: number) => void }) {
  return (
    <ul className="results">
      {results.map((r) => (
        <li key={`${r.start_time}-${r.end_time}`} className="result">
          <div className="result-head">
            <button className="time-chip" onClick={() => onSeek(r.start_time)} title="Play from here">
              ▶ {formatTime(r.start_time)}–{formatTime(r.end_time)}
            </button>
            <span className="relevance" title="Relevance">
              <span className="relevance-bar" style={{ width: `${Math.round(r.relevance_score * 100)}%` }} />
              <span className="relevance-label">{Math.round(r.relevance_score * 100)}%</span>
            </span>
          </div>
          <p className="result-text">{r.text}</p>
        </li>
      ))}
    </ul>
  )
}
