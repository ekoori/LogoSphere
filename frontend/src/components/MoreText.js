// A member's text in a list: line breaks and links kept, cut to a few lines,
// with "more…" to open the rest in place. The link shows only when the text
// runs past those lines at the width it has.
import React, { useLayoutEffect, useRef, useState } from 'react';
import PropTypes from 'prop-types';
import LinkedText from './LinkedText';

const MoreText = ({ text, lines = 5, className = '' }) => {
    const ref = useRef(null);
    const [open, setOpen] = useState(false);
    const [cut, setCut] = useState(false);

    useLayoutEffect(() => {
        const el = ref.current;
        if (!el || open) return undefined;
        const check = () => setCut(el.scrollHeight > el.clientHeight + 1);
        check();
        if (typeof ResizeObserver === 'undefined') return undefined;
        const watch = new ResizeObserver(check);
        watch.observe(el);
        return () => watch.disconnect();
    }, [text, lines, open]);

    if (!(text || '').trim()) return null;
    return (
        <div className={`mt-wrap ${className}`.trim()}>
            <LinkedText ref={ref} text={text} className={open ? 'mt-text' : 'mt-text is-cut'}
                        style={open ? undefined : { WebkitLineClamp: lines }} />
            {(cut || open) && (
                <button type="button" className="mt-toggle" aria-expanded={open}
                        onClick={(e) => { e.stopPropagation(); setOpen(!open); }}>
                    {open ? 'less' : 'more…'}
                </button>
            )}
        </div>
    );
};

MoreText.propTypes = {
    text: PropTypes.string,
    lines: PropTypes.number,
    className: PropTypes.string,
};

export default MoreText;
