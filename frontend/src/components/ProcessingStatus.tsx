import type { ContentStatus } from '../api'
import { STATUS_LABELS } from '../statusLabels'

const STEPS: ContentStatus[] = ['pending', 'extracting_media', 'transcribing', 'generating_vectors', 'ready']

interface Props {
  status: ContentStatus
  retrying: boolean
  onRetry: () => void
}

export function ProcessingStatus({ status, retrying, onRetry }: Props) {
  if (status === 'failed') {
    return (
      <div className="card status-card failed" role="alert">
        <p>Processing failed. The video may be unavailable, or a service had a temporary problem.</p>
        <button onClick={onRetry} disabled={retrying}>
          {retrying ? 'Retrying…' : 'Retry'}
        </button>
      </div>
    )
  }

  const current = STEPS.indexOf(status)
  return (
    <div className="card status-card">
      <ol className="steps">
        {STEPS.map((step, i) => (
          <li key={step} className={i < current ? 'done' : i === current ? 'current' : ''}>
            {STATUS_LABELS[step]}
          </li>
        ))}
      </ol>
      <p className="hint">
        Status updates live. Transcription takes a few minutes for long videos — you can leave this page
        open.
      </p>
    </div>
  )
}
