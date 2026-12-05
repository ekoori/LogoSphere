// File: ./frontend/src/components/Header.js
// Description: Fixed top navigation and branding for LogoSphere.
// Class: Header — brand wordmark, primary nav, notifications, and account menu.
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import '../styles/App.css';
import { useLogin } from '../App';  // Import the useLogin hook from App.js
import NotificationPanel from './NotificationPanel';
import Avatar from './Avatar';
import { ModeSwitch } from './UiMode';
import api from '../api';
import { useTheme } from '../utils/theme';
import { useSimple } from '../utils/useSimple';
import { DONATIONS_OPEN } from '../pages/Donate';
import ProblemFlag from './ProblemFlag';
import { PhoneIcon, PlayLink } from './GetTheApp';

// The search box in the top bar (and in the mobile drawer). Submitting goes to
// the search page, which does the actual searching.
const SearchForm = ({ onSubmitted, compact = false }) => {
    const navigate = useNavigate();
    const [q, setQ] = useState('');
    const submit = (e) => {
        e.preventDefault();
        const term = q.trim();
        if (!term) { navigate('/search'); } else { navigate(`/search?q=${encodeURIComponent(term)}`); }
        setQ('');
        if (onSubmitted) onSubmitted();
    };
    return (
        <form className={`nav-search ${compact ? 'nav-search--compact' : ''}`} role="search" onSubmit={submit}>
            <span className="nav-search-icon" aria-hidden="true">⌕</span>
            <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search people, spheres, openings…"
                aria-label="Search"
            />
        </form>
    );
};

// Hand-drawn sun/leaf brand mark — sits beside the wordmark.
const BrandMark = () => (
    <svg className="brand-mark" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <circle cx="16" cy="16" r="6.5" fill="currentColor" />
        <g stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M16 2.5v3.5M16 26v3.5M29.5 16H26M6 16H2.5" />
            <path d="M25.5 6.5l-2.4 2.4M8.9 23.1l-2.4 2.4M25.5 25.5l-2.4-2.4M8.9 8.9L6.5 6.5" />
        </g>
    </svg>
);

const Header = () => {
    const { isLoggedIn, userId, userName, handleLogout, isPlatformAdmin, authChecked } = useLogin();
    const { effective: effectiveTheme, setTheme } = useTheme();
    const simple = useSimple();
    // Until the session check answers, offer neither "Log in" nor the
    // account: a signed-in member used to see "Log in" flash on every load.
    const signedOut = authChecked && !isLoggedIn;
    // Show the user's first name on the account button when signed in.
    const accountLabel = (isLoggedIn && userName) ? userName.split(/\s+/)[0] : 'Account';
    const [notificationsVisible, setNotificationsVisible] = useState(false);
    const [notifications, setNotifications] = useState([]);
    const [unreadCount, setUnreadCount] = useState(0);
    const [accountOpen, setAccountOpen] = useState(false);
    const [menuOpen, setMenuOpen] = useState(false);
    const accountRef = useRef(null);

    const closeMenu = () => setMenuOpen(false);

    const fetchNotifications = useCallback(async () => {
        if (!isLoggedIn) return;
        try {
            const res = await api.get('/api/notifications');
            setNotifications(res.data?.notifications || []);
            setUnreadCount(res.data?.unread_count || 0);
        } catch (_) {
            // Logged out mid-poll, or a transient error — just leave the last
            // known state rather than surface an error for a background poll.
        }
    }, [isLoggedIn]);

    // Poll every 60s, plus an immediate fetch whenever login state changes.
    useEffect(() => {
        fetchNotifications();
        const id = setInterval(fetchNotifications, 60_000);
        return () => clearInterval(id);
    }, [fetchNotifications]);

    const toggleNotifications = () => {
        setNotificationsVisible((v) => {
            if (!v) fetchNotifications(); // catch anything received since the last poll
            return !v;
        });
    };

    const handleItemClick = async (n) => {
        if (n.is_read) return;
        setNotifications((prev) => prev.map((x) => (x.notification_id === n.notification_id ? { ...x, is_read: true } : x)));
        setUnreadCount((c) => Math.max(0, c - 1));
        try {
            await api.post('/api/notifications/read', { created_at: n.created_at, notification_id: n.notification_id });
        } catch (_) { /* best-effort */ }
    };

    const handleMarkAllRead = async () => {
        setNotifications((prev) => prev.map((x) => ({ ...x, is_read: true })));
        setUnreadCount(0);
        try {
            await api.post('/api/notifications/read_all');
        } catch (_) { /* best-effort */ }
    };

    // Close the account menu when clicking outside of it.
    useEffect(() => {
        const onClick = (e) => {
            if (accountRef.current && !accountRef.current.contains(e.target)) {
                setAccountOpen(false);
            }
        };
        document.addEventListener('mousedown', onClick);
        return () => document.removeEventListener('mousedown', onClick);
    }, []);

    // Lock body scroll while the mobile nav drawer is open.
    useEffect(() => {
        document.body.classList.toggle('nav-menu-open', menuOpen);
        return () => document.body.classList.remove('nav-menu-open');
    }, [menuOpen]);

    return (
        <>
        {/* .site-header scopes the sticky top-bar styles: pages use their own
            <header> elements for heroes and must not inherit this layout. */}
        <header className="site-header">
            <div className="brand">
                <Link to="/" onClick={closeMenu}>
                    <BrandMark />
                    <span className="brand-word">Logo<b>Sphere</b></span>
                </Link>
            </div>

            <nav className={`nav-menu ${menuOpen ? 'is-open' : ''}`}>
                <ul className="nav-primary">
                    <li><Link to="/spheres" onClick={closeMenu}>Spheres</Link></li>
                    {!simple && <li><Link to="/alliances" onClick={closeMenu}>Alliances</Link></li>}
                    {!simple && <li><Link to="/projects" onClick={closeMenu}>Projects</Link></li>}
                    <li><Link to="/openings" onClick={closeMenu}>Openings</Link></li>
                    <li><Link to="/events" onClick={closeMenu}>Events</Link></li>
                    <li><Link to="/meaning-graph" onClick={closeMenu}>Meaning Graph</Link></li>
                    {/* Items that live in the top bar on desktop but belong in the
                        drawer on mobile. */}
                    {isLoggedIn && <li className="nav-drawer-only"><Link to="/messages" onClick={closeMenu}>Messages</Link></li>}
                    {isLoggedIn && <li className="nav-drawer-only"><Link to="/nearby" onClick={closeMenu}>Near you</Link></li>}
                    {isLoggedIn && <li className="nav-drawer-only nav-drawer-search"><SearchForm onSubmitted={closeMenu} /></li>}
                    {DONATIONS_OPEN && <li className="nav-drawer-only"><Link to="/donate" onClick={closeMenu}>Donate 💛</Link></li>}
                    <li className="nav-drawer-only"><Link to="/profile" onClick={closeMenu}>Profile</Link></li>
                    <li className="nav-drawer-only"><Link to="/how-it-works" onClick={closeMenu}>How it Works</Link></li>
                    <li className="nav-drawer-only"><Link to="/about" onClick={closeMenu}>About</Link></li>
                    <li className="nav-drawer-only">
                        <PlayLink className="nav-drawer-app" onClick={closeMenu}>
                            <PhoneIcon /> Get the Android app
                        </PlayLink>
                    </li>
                    <li className="nav-drawer-only"><ProblemFlag signedIn={!!isLoggedIn} asMenuItem /></li>
                    <li className="nav-drawer-only">
                        <button type="button" className="nav-drawer-theme"
                                onClick={() => setTheme(effectiveTheme === 'dark' ? 'light' : 'dark')}>
                            {effectiveTheme === 'dark' ? '☀ Light mode' : '☾ Dark mode'}
                        </button>
                    </li>
                    {isLoggedIn && (
                        <li className="nav-drawer-only"><ModeSwitch className="nav-drawer-theme" onDone={closeMenu} /></li>
                    )}
                    {signedOut && <li className="nav-drawer-only"><Link to="/login" onClick={closeMenu}>Log in</Link></li>}
                </ul>
            </nav>

            <div className="nav-actions">
                {isLoggedIn && <div className="nav-bar-only nav-search-slot"><SearchForm compact /></div>}
                {DONATIONS_OPEN && <Link to="/donate" className="donate-link nav-bar-only">Donate 💛</Link>}

                <button
                    className="theme-toggle nav-bar-only"
                    onClick={() => setTheme(effectiveTheme === 'dark' ? 'light' : 'dark')}
                    aria-label={effectiveTheme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                    title={effectiveTheme === 'dark' ? 'Light mode' : 'Dark mode'}
                >
                    <span aria-hidden="true">{effectiveTheme === 'dark' ? '☀' : '☾'}</span>
                </button>
                <ProblemFlag signedIn={!!isLoggedIn} className="nav-bar-only" />
                <div className="notification-icon">
                    <button id="notification-bell" onClick={toggleNotifications} aria-label="Toggle notifications">
                        🔔
                        {unreadCount > 0 && (
                            <span className="notification-badge">{unreadCount > 9 ? '9+' : unreadCount}</span>
                        )}
                    </button>
                    <NotificationPanel
                        notifications={notifications}
                        isVisible={notificationsVisible}
                        onClose={() => setNotificationsVisible(false)}
                        onItemClick={handleItemClick}
                        onMarkAllRead={handleMarkAllRead}
                    />
                </div>

                <div className="account" ref={accountRef}>
                    <button
                        className="account-toggle"
                        onClick={() => setAccountOpen((v) => !v)}
                        aria-haspopup="true"
                        aria-expanded={accountOpen}
                    >
                        {isLoggedIn
                            ? <Avatar userId={userId} name={userName} size={28} />
                            : <span className="account-avatar">◍</span>}
                        <span className="account-label">{accountLabel}</span>
                        <span className="account-caret">▾</span>
                    </button>
                    {accountOpen && (
                        <div className="account-menu" role="menu">
                            <Link to="/profile" onClick={() => setAccountOpen(false)}>Profile</Link>
                            <Link to="/settings" onClick={() => setAccountOpen(false)}>Settings</Link>
                            {isLoggedIn && <Link to="/messages" onClick={() => setAccountOpen(false)}>Messages</Link>}
                            {isLoggedIn && <Link to="/nearby" onClick={() => setAccountOpen(false)}>Near you</Link>}
                            {isLoggedIn && <ModeSwitch onDone={() => setAccountOpen(false)} />}
                            {isPlatformAdmin && <Link to="/admin" onClick={() => setAccountOpen(false)}>Platform admin</Link>}
                            <Link to="/how-it-works" onClick={() => setAccountOpen(false)}>How it Works</Link>
                            <Link to="/about" onClick={() => setAccountOpen(false)}>About</Link>
                            <div className="menu-divider" />
                            {isLoggedIn
                                ? <button onClick={() => { setAccountOpen(false); handleLogout(); }}>Log out</button>
                                : <Link to="/login" onClick={() => setAccountOpen(false)}>Log in</Link>}
                        </div>
                    )}
                </div>

                {signedOut && <Link to="/login" className="auth-action nav-bar-only">Log in</Link>}

                {/* Hamburger — only shown on mobile (CSS). Toggles the nav drawer. */}
                <button
                    className="nav-toggle"
                    onClick={() => setMenuOpen((v) => !v)}
                    aria-label={menuOpen ? 'Close menu' : 'Open menu'}
                    aria-expanded={menuOpen}
                >
                    <span className={`nav-toggle-bars ${menuOpen ? 'is-open' : ''}`} aria-hidden="true">
                        <span /><span /><span />
                    </span>
                </button>
            </div>
        </header>

        {/* Drawer scrim — kept OUTSIDE <header> because the header's
            backdrop-filter would otherwise become the containing block for a
            fixed-position child and clip the overlay to the header. */}
        {menuOpen && <div className="nav-scrim" onClick={closeMenu} aria-hidden="true" />}
        </>
    );
};

export default Header;
