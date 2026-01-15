import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'
import './Layout.css'

export default function Layout({ children }) {
    const { user, signOut, isAdmin } = useAuth()
    const location = useLocation()

    const handleSignOut = async () => {
        try {
            await signOut()
        } catch (error) {
            console.error('Sign out error:', error)
        }
    }

    return (
        <div className="layout">
            <header className="navbar">
                <div className="container navbar-content">
                    <Link to="/" className="navbar-brand">
                        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                        </svg>
                        <span>SecureSlotVPN</span>
                    </Link>

                    <nav className="navbar-nav">
                        <Link
                            to="/"
                            className={`nav-link ${location.pathname === '/' ? 'active' : ''}`}
                        >
                            Dashboard
                        </Link>
                        {isAdmin() && (
                            <Link
                                to="/admin"
                                className={`nav-link ${location.pathname === '/admin' ? 'active' : ''}`}
                            >
                                Admin
                            </Link>
                        )}
                    </nav>

                    <div className="navbar-user">
                        <span className="user-email">{user?.email}</span>
                        {isAdmin() && <span className="badge badge-info">Admin</span>}
                        <button onClick={handleSignOut} className="btn btn-ghost btn-sm">
                            Sign Out
                        </button>
                    </div>
                </div>
            </header>

            <main className="main-content">
                {children}
            </main>

            <footer className="footer">
                <div className="container">
                    <p>SecureSlotVPN &copy; {new Date().getFullYear()}</p>
                </div>
            </footer>
        </div>
    )
}
