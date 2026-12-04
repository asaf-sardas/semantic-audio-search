import { api, ApiError, errorMessage, formatTime } from '../api'

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => vi.unstubAllGlobals())

describe('errorMessage', () => {
  it('uses a string detail as is', () => {
    expect(errorMessage({ detail: 'Content not found' }, 404)).toBe('Content not found')
  })

  it('joins FastAPI validation errors with their field names', () => {
    const body = { detail: [{ loc: ['body', 'query'], msg: 'String should have at least 3 characters' }] }
    expect(errorMessage(body, 422)).toBe('query: String should have at least 3 characters')
  })

  it('falls back to the status code', () => {
    expect(errorMessage(null, 500)).toBe('Request failed (500)')
  })
})

describe('api', () => {
  it('throws ApiError with the backend message', async () => {
    mockFetch(409, { detail: 'Content is not ready for search yet (status: transcribing)' })

    const error = await api.search('vid1', 'hello', 5).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(409)
    expect((error as ApiError).message).toContain('not ready')
  })

  it('sends user_id with a search only when logged in', async () => {
    const fetchMock = mockFetch(200, { id: null, query: 'q', results: [] })

    await api.search('vid1', 'question', 5)
    await api.search('vid1', 'question', 5, 'user-1')

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/search/')
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/search/?user_id=user-1')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ query: 'question', content_id: 'vid1', top_k: 5 })
  })

  it('processes a URL as a YouTube source', async () => {
    const fetchMock = mockFetch(200, { id: 'abc' })

    await api.processContent('https://youtu.be/abc')

    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/content/process')
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ url: 'https://youtu.be/abc', source_type: 'youtube' })
  })
})

describe('formatTime', () => {
  it.each([
    [0, '0:00'],
    [75.9, '1:15'],
    [3725, '1:02:05'],
  ])('%s seconds -> %s', (seconds, expected) => {
    expect(formatTime(seconds)).toBe(expected)
  })
})
