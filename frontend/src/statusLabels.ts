import type { ContentStatus } from './api'

export const STATUS_LABELS: Record<ContentStatus, string> = {
  pending: 'Queued',
  extracting_media: 'Downloading audio',
  transcribing: 'Transcribing',
  generating_vectors: 'Indexing',
  ready: 'Ready',
  failed: 'Failed',
}
