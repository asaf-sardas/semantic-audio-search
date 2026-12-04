import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import { HistoryPage } from './pages/HistoryPage'
import { LoginPage } from './pages/LoginPage'
import { SearchPage } from './pages/SearchPage'

export default function App() {
  const { user, logout } = useAuth()

  return (
    <>
      <header className="app-header">
        <Link to="/" className="brand">
          🎧 Semantic Audio Search
        </Link>
        <nav>
          <NavLink to="/" end>
            Search
          </NavLink>
          <NavLink to="/history">History</NavLink>
          {user ? (
            <>
              <span className="user-email">{user.email}</span>
              <button className="link-button" onClick={logout}>
                Log out
              </button>
            </>
          ) : (
            <NavLink to="/login">Log in</NavLink>
          )}
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<SearchPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </main>
    </>
  )
}
