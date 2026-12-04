import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { api, type Content, type HistoryItem } from '../api'
import { AuthProvider } from '../auth'
import { HistoryPage } from '../pages/HistoryPage'

const ITEMS: HistoryItem[] = [
  {
    id: 'h1',
    user_id: 'user-1',
    content_id: 'RcGyVTAoXEU',
    search_query: 'which hormone helps',
    results: [{ start_time: 466, end_time: 490, text: 'oxytocin', relevance_score: 0.58 }],
    searched_at: '2026-12-04T10:00:00Z',
  },
  {
    id: 'h2',
    user_id: 'user-1',
    content_id: 'RcGyVTAoXEU',
    search_query: 'cookie recipe',
    results: [],
    searched_at: '2026-12-04T09:00:00Z',
  },
]

function renderHistory(loggedIn = true) {
  if (loggedIn) localStorage.setItem('sas_user', JSON.stringify({ id: 'user-1', email: 'a@b.c' }))
  render(
    <MemoryRouter initialEntries={['/history']}>
      <AuthProvider>
        <Routes>
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/login" element={<p>login page</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  )
}

function mockHistory(items = ITEMS) {
  vi.spyOn(api, 'getHistory').mockResolvedValue(items)
  vi.spyOn(api, 'getContent').mockResolvedValue({ id: 'RcGyVTAoXEU', title: 'How to Make Stress Your Friend' } as Content)
}

afterEach(() => vi.restoreAllMocks())

describe('HistoryPage', () => {
  it('lists searches with video title and links to the moment', async () => {
    mockHistory()
    renderHistory()

    expect(await screen.findByText('“which hormone helps”')).toBeInTheDocument()
    expect((await screen.findAllByText('How to Make Stress Your Friend')).length).toBe(2)
    expect(screen.getByRole('link', { name: /7:46–8:10/ })).toHaveAttribute('href', '/?v=RcGyVTAoXEU&t=466')
    expect(screen.getByText('No matching moment was found.')).toBeInTheDocument()
    expect(api.getContent).toHaveBeenCalledTimes(1) // one request per distinct video
  })

  it('deletes one item', async () => {
    mockHistory()
    const remove = vi.spyOn(api, 'deleteHistoryItem').mockResolvedValue({ message: 'ok' })
    renderHistory()

    const item = (await screen.findByText('“cookie recipe”')).closest('li')!
    await userEvent.click(within(item).getByRole('button', { name: /Delete/ }))

    expect(remove).toHaveBeenCalledWith('user-1', 'h2')
    expect(screen.queryByText('“cookie recipe”')).not.toBeInTheDocument()
    expect(screen.getByText('“which hormone helps”')).toBeInTheDocument()
  })

  it('clears everything after confirming', async () => {
    mockHistory()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const clear = vi.spyOn(api, 'clearHistory').mockResolvedValue({ message: 'ok', deleted: 2 })
    renderHistory()

    await userEvent.click(await screen.findByRole('button', { name: 'Clear all' }))

    expect(clear).toHaveBeenCalledWith('user-1')
    expect(await screen.findByText(/No searches yet/)).toBeInTheDocument()
  })

  it('redirects to login when logged out', () => {
    renderHistory(false)

    expect(screen.getByText('login page')).toBeInTheDocument()
  })
})
