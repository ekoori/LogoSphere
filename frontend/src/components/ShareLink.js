// Share an opening, group or profile: the system's share sheet where there is
// one (phones, and most desktop browsers), else the link is copied. The link is
// the page's plain address, which carries its own preview (backend/app/utils/
// share_meta.py) - what anyone it reaches sees is what a direct link shows
// (backend/app/utils/links.py).
import React, { useEffect, useRef, useState } from 'react';
import PropTypes from 'prop-types';
import '../styles/ShareLink.css';

export const shareUrl = (path) => `${window.location.origin}${path}`;

export default function ShareLink({ path, title, onBanner = false, className = '' }) {
    const [note, setNote] = useState('');
    const timer = useRef(null);
    useEffect(() => () => clearTimeout(timer.current), []);

    const say = (text) => {
        setNote(text);
        clearTimeout(timer.current);
        timer.current = setTimeout(() => setNote(''), 2500);
    };

    const share = async () => {
        const url = shareUrl(path);
        if (typeof navigator.share === 'function') {
            try {
                await navigator.share({ title, url });
                return;
            } catch (e) {
                if (e?.name === 'AbortError') return;      // closed the sheet
            }
        }
        try {
            await navigator.clipboard.writeText(url);
            say('Link copied');
        } catch {
            say("Couldn't copy the link");
        }
    };

    return (
        <button type="button" className={`share-link${onBanner ? ' share-link--banner' : ''} ${className}`.trim()}
                onClick={share} aria-label={title ? `Share ${title}` : 'Share'}>
            <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
                <path d="M12 15V3m0 0L7.5 7.5M12 3l4.5 4.5M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7" fill="none"
                      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span aria-live="polite">{note || 'Share'}</span>
        </button>
    );
}

ShareLink.propTypes = {
    path: PropTypes.string.isRequired,
    title: PropTypes.string,
    onBanner: PropTypes.bool,
    className: PropTypes.string,
};
