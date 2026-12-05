// The tab's title. The server writes each page's own into index.html (for link
// previews: backend/app/utils/share_meta.py); in the app, pages that show one
// thing set theirs here and the router puts the plain one back on every move.
import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';

export const SITE_NAME = 'LogoSphere';

// The same words as the server's PAGES, for moves inside the app.
const TITLES = {
    '/about': 'An economy that remembers why',
    '/how-it-works': 'Favors, remembered: how LogoSphere works',
    '/privacy': 'What we keep, and why',
    '/tos': 'The terms, in plain words',
    '/child-safety': 'Child safety standards',
    '/contribute': 'Help build LogoSphere',
    '/donate': 'Keep LogoSphere running',
    '/meaning-graph': 'What we care about, and how it connects',
    '/register': 'Join LogoSphere',
    '/login': 'Sign in',
    '/openings': 'Openings',
    '/spheres': 'Spheres',
    '/alliances': 'Alliances',
    '/projects': 'Projects',
    '/events': 'Events',
    '/messages': 'Messages',
};

export const titleFor = (path) => (TITLES[path] ? `${TITLES[path]} · ${SITE_NAME}` : SITE_NAME);

/** A page's own title while it shows; nothing until it knows it. */
export function useDocumentTitle(title) {
    useEffect(() => {
        if (!title) return undefined;
        document.title = `${title} · ${SITE_NAME}`;
        return () => { document.title = SITE_NAME; };
    }, [title]);
}

/** In the router: each move inside the app starts from the plain title (the first page keeps the server's). */
export function useRouteTitle() {
    const { pathname } = useLocation();
    const first = useRef(true);
    useEffect(() => {
        if (first.current) {
            first.current = false;
            return;
        }
        document.title = titleFor(pathname);
    }, [pathname]);
}
