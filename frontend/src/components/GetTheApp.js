// The Android app on Google Play, promoted from the site: a pill in the footer
// (every page), a card in the home page's side column, a row in the phone menu
// and a button on About. Our own look on purpose: Google allows its Play logo
// only inside the official badge, so these name the store in words.
import React from 'react';
import '../styles/GetTheApp.css';

export const PLAY_URL = 'https://play.google.com/store/apps/details?id=earth.logosphere.app';

export const PhoneIcon = ({ className = 'gta-phone' }) => (
    <svg className={className} viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <rect x="6.5" y="2.5" width="11" height="19" rx="2.6" stroke="currentColor" strokeWidth="1.8" />
        <path d="M10.6 18.4h2.8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
);

// Every link to the store opens it in a new tab and passes nothing along.
export const PlayLink = ({ className, children, onClick }) => (
    <a className={className} href={PLAY_URL} target="_blank" rel="noopener noreferrer" onClick={onClick}>
        {children}
    </a>
);

// In the footer's dark band.
export const AppPill = () => (
    <PlayLink className="gta-pill">
        <PhoneIcon />
        <span><b>Get the Android app</b> on Google Play</span>
    </PlayLink>
);

// In the home page's side column.
export const AppCard = () => (
    <section className="gta-card" aria-label="The Android app">
        <div className="gta-card-head">
            <PhoneIcon />
            <h4>LogoSphere on your phone</h4>
        </div>
        <p>Everything the site does, in an Android app.</p>
        <PlayLink className="gta-btn">Get it on Google Play</PlayLink>
    </section>
);
