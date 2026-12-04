import { formatTime, type Content, type ContentStatus } from '../api'
import { STATUS_LABELS } from '../statusLabels'

export function VideoCard({ content, status }: { content: Content; status: ContentStatus }) {
  return (
    <div className="card video-card">
      {content.thumbnail_url && <img src={content.thumbnail_url} alt="" className="thumbnail" />}
      <div className="video-info">
        <h2>{content.title}</h2>
        <p className="meta">
          {content.duration != null && <span>{formatTime(content.duration)}</span>}
          <a href={content.url} target="_blank" rel="noreferrer">
            Open on YouTube
          </a>
        </p>
        <span className={`badge badge-${status}`}>{STATUS_LABELS[status]}</span>
      </div>
    </div>
  )
}
