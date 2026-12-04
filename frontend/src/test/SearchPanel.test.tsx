import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { api } from '../api'
import { AuthProvider } from '../auth'
import { SearchPanel } from '../components/SearchPanel'

function renderPanel(onSeek = vi.fn()) {
  render(
    <AuthProvider>
      <SearchPanel contentId="vid1" onSeek={onSeek} />
    </AuthProvider>,
  )
  return onSeek
}

async function ask(question: string) {
  await userEvent.type(screen.getByLabelText('Ask about this video'), question)
  await userEvent.click(screen.getByRole('button', { name: 'Search' }))
}

afterEach(() => vi.restoreAllMocks())

describe('SearchPanel', () => {
  it('shows results with time range, relevance and text', async () => {
    vi.spyOn(api, 'search').mockResolvedValue({
      id: null,
      query: 'q',
      results: [{ start_time: 445, end_time: 490, text: 'Oxytocin is a stress hormone.', relevance_score: 0.58 }],
    })
    renderPanel()

    await ask('which hormone helps?')

    expect(await screen.findByText('Oxytocin is a stress hormone.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /7:25–8:10/ })).toBeInTheDocument()
    expect(screen.getByText('58%')).toBeInTheDocument()
  })

  it('clicking a time chip seeks the player to the result start', async () => {
    vi.spyOn(api, 'search').mockResolvedValue({
      id: null,
      query: 'q',
      results: [{ start_time: 125.4, end_time: 140, text: 'Some moment', relevance_score: 0.5 }],
    })
    const onSeek = renderPanel()

    await ask('find the moment')
    await userEvent.click(await screen.findByRole('button', { name: /2:05–2:20/ }))

    expect(onSeek).toHaveBeenCalledWith(125.4)
  })

  it('shows a message when nothing relevant is found', async () => {
    vi.spyOn(api, 'search').mockResolvedValue({ id: null, query: 'q', results: [] })
    renderPanel()

    await ask('chocolate cookie recipe')

    expect(await screen.findByText(/No matching moment/)).toBeInTheDocument()
  })

  it('shows the backend error', async () => {
    vi.spyOn(api, 'search').mockRejectedValue(new Error('Content is not ready for search yet'))
    renderPanel()

    await ask('anything here')

    expect(await screen.findByText('Content is not ready for search yet')).toBeInTheDocument()
  })

  it('needs at least 3 characters to search', async () => {
    renderPanel()

    await userEvent.type(screen.getByLabelText('Ask about this video'), 'hi')

    expect(screen.getByRole('button', { name: 'Search' })).toBeDisabled()
  })

  it('passes the logged-in user so the search is saved to history', async () => {
    localStorage.setItem('sas_user', JSON.stringify({ id: 'user-1', email: 'a@b.c' }))
    const search = vi.spyOn(api, 'search').mockResolvedValue({ id: 'h1', query: 'q', results: [] })
    renderPanel()

    await ask('saved question')

    expect(search).toHaveBeenCalledWith('vid1', 'saved question', 5, 'user-1')
  })
})
