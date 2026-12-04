import { act, renderHook } from '@testing-library/react'
import type { ContentStatus } from '../api'
import { useContentStatus } from '../hooks/useContentStatus'

class FakeEventSource {
  static instances: FakeEventSource[] = []
  readonly url: string
  closed = false
  private listeners: Record<string, ((event: MessageEvent) => void)[]> = {}

  constructor(url: string) {
    this.url = url
    FakeEventSource.instances.push(this)
  }

  addEventListener(type: string, listener: (event: MessageEvent) => void) {
    ;(this.listeners[type] ??= []).push(listener)
  }

  close() {
    this.closed = true
  }

  emitStatus(status: ContentStatus) {
    const event = new MessageEvent('status', { data: JSON.stringify({ status }) })
    this.listeners.status?.forEach((listener) => listener(event))
  }
}

beforeEach(() => {
  FakeEventSource.instances = []
  vi.stubGlobal('EventSource', FakeEventSource)
})
afterEach(() => vi.unstubAllGlobals())

describe('useContentStatus', () => {
  it('follows the SSE stream and closes it when ready', () => {
    const { result } = renderHook(() => useContentStatus('vid1', 'pending'))
    const source = FakeEventSource.instances[0]
    expect(source.url).toBe('/api/v1/content/vid1/events')
    expect(result.current).toBe('pending')

    act(() => source.emitStatus('transcribing'))
    expect(result.current).toBe('transcribing')

    act(() => source.emitStatus('ready'))
    expect(result.current).toBe('ready')
    expect(source.closed).toBe(true)
  })

  it('closes the stream when processing fails', () => {
    const { result } = renderHook(() => useContentStatus('vid1', 'transcribing'))

    act(() => FakeEventSource.instances[0].emitStatus('failed'))

    expect(result.current).toBe('failed')
    expect(FakeEventSource.instances[0].closed).toBe(true)
  })

  it.each<ContentStatus>(['ready', 'failed'])('opens no stream when the content is already %s', (status) => {
    const { result } = renderHook(() => useContentStatus('vid1', status))

    expect(result.current).toBe(status)
    expect(FakeEventSource.instances).toHaveLength(0)
  })

  it('closes the stream on unmount', () => {
    const { unmount } = renderHook(() => useContentStatus('vid1', 'pending'))

    unmount()

    expect(FakeEventSource.instances[0].closed).toBe(true)
  })

  it('starts over after a retry (failed -> pending)', () => {
    const { result, rerender } = renderHook(({ status }) => useContentStatus('vid1', status), {
      initialProps: { status: 'failed' as ContentStatus },
    })
    expect(FakeEventSource.instances).toHaveLength(0)

    rerender({ status: 'pending' })

    expect(result.current).toBe('pending')
    expect(FakeEventSource.instances).toHaveLength(1)
  })
})
