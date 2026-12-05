// Plain text as a member wrote it, with its line breaks kept and its web
// addresses clickable. A page on this site opens here; any other address opens
// in a new tab and passes nothing along.
import React, { forwardRef } from 'react';
import { Link } from 'react-router-dom';
import { splitLinks } from '../utils/textLinks';
import '../styles/LinkedText.css';

const LinkedText = forwardRef(({ text, className = '', ...rest }, ref) => {
    const pieces = splitLinks((text || '').trim());
    if (!pieces.length) return null;
    return (
        <p ref={ref} className={`lt-text ${className}`.trim()} {...rest}>
            {pieces.map((p, i) => {
                if (typeof p === 'string') return p;
                if (p.path) return <Link key={i} to={p.path}>{p.shown}</Link>;
                return <a key={i} href={p.url} target="_blank" rel="noopener noreferrer nofollow ugc">{p.shown}</a>;
            })}
        </p>
    );
});
LinkedText.displayName = 'LinkedText';

export default LinkedText;
