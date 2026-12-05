// For someone who opened a direct link from outside: signed out, or a member
// of another sphere. What they see is what a link shows (server:
// app/utils/links.py): what the thing is, not who is in it - except in the
// demo, where everyone is an AI persona and everything shows.
import React from 'react';
import PropTypes from 'prop-types';
import { Link, useLocation } from 'react-router-dom';
import '../styles/OutsideNote.css';

const OPENINGS = ['offer', 'need', 'opening'];

export function OutsideNote({ noun, signedIn, sphere = null, isDemo = false, compact = false }) {
    const location = useLocation();
    const from = { from: location };
    const more = OPENINGS.includes(noun) ? 'who posted it and to respond' : 'who is in it and to take part';
    let words;
    if (isDemo) {
        words = signedIn
            ? <>This is part of LogoSphere&rsquo;s demo, where the members are AI personas. Join the demo to take part.</>
            : <>This is part of LogoSphere&rsquo;s demo, where the members are AI personas. Sign in or join to try it.</>;
    } else if (signedIn) {
        words = sphere?.id
            ? <>This {noun} is in <Link to={`/sphere?id=${sphere.id}`}>{sphere.name || 'another sphere'}</Link>. Join that sphere to see {more}.</>
            : <>Only its members see {OPENINGS.includes(noun) ? `who posted this ${noun}` : `who is in this ${noun}`}.</>;
    } else {
        words = <>You&rsquo;re seeing what this {noun} is. Sign in to see {more}.</>;
    }
    return (
        <div className={`on-note${compact ? ' on-note--compact' : ''}`} role="note">
            <p className="on-note-words">{words}</p>
            {!signedIn && (
                <div className="on-note-actions">
                    <Link className="btn btn-primary on-note-btn" to="/login" state={from}>Sign in</Link>
                    <Link className="btn btn-ghost on-note-btn" to="/register" state={from}>Join LogoSphere</Link>
                </div>
            )}
        </div>
    );
}

OutsideNote.propTypes = {
    noun: PropTypes.string.isRequired,
    signedIn: PropTypes.bool,
    sphere: PropTypes.shape({ id: PropTypes.string, name: PropTypes.string }),
    isDemo: PropTypes.bool,
    compact: PropTypes.bool,
};

/** In place of a page a signed-out visitor may not open. */
export function SignInToSee({ what }) {
    const location = useLocation();
    return (
        <div className="on-note on-note--page" role="note">
            <p className="on-note-words">{what} Sign in to see it.</p>
            <div className="on-note-actions">
                <Link className="btn btn-primary on-note-btn" to="/login" state={{ from: location }}>Sign in</Link>
                <Link className="btn btn-ghost on-note-btn" to="/register" state={{ from: location }}>Join LogoSphere</Link>
            </div>
        </div>
    );
}

SignInToSee.propTypes = { what: PropTypes.node.isRequired };
