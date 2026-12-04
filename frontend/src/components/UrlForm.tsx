import { useState, type FormEvent } from 'react'

const YOUTUBE_URL = /^(https?:\/\/)?(www\.|m\.)?(youtube\.com\/(watch\?|shorts\/|live\/)|youtu\.be\/)/i

interface Props {
  busy: boolean
  error: string | null
  onSubmit: (url: string) => void
}

export function UrlForm({ busy, error, onSubmit }: Props) {
  const [url, setUrl] = useState('')
  const [localError, setLocalError] = useState<string | null>(null)

  function submit(event: FormEvent) {
    event.preventDefault()
    const trimmed = url.trim()
    if (!YOUTUBE_URL.test(trimmed)) {
      setLocalError('Please paste a YouTube video link, e.g. https://www.youtube.com/watch?v=...')
      return
    }
    setLocalError(null)
    onSubmit(trimmed)
  }

  return (
    <form className="card url-form" onSubmit={submit}>
      <label htmlFor="url">YouTube video</label>
      <div className="row">
        <input
          id="url"
          type="text"
          placeholder="https://www.youtube.com/watch?v=..."
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          disabled={busy}
        />
        <button type="submit" disabled={busy || !url.trim()}>
          {busy ? 'Loading…' : 'Open'}
        </button>
      </div>
      <p className="hint">Already processed videos open instantly; new ones are transcribed first.</p>
      {(localError ?? error) && <p className="error">{localError ?? error}</p>}
    </form>
  )
}
