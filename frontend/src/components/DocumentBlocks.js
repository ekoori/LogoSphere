// A document's words as the server parsed them (app/utils/documents.py): headings, paragraphs, lists,
// bold and links. Drawn from data only: no HTML from the document reaches the page.
import React from 'react';
import PropTypes from 'prop-types';
import '../styles/Volunteering.css';

function Spans({ spans }) {
    return spans.map((s, i) => {
        const words = s.bold ? <strong>{s.text}</strong> : s.text;
        // The server lets only http, https and mailto through; checked again here all the same.
        if (s.link && /^(https?:|mailto:)/i.test(s.link)) {
            return <a key={i} href={s.link} target="_blank" rel="noopener noreferrer nofollow">{words}</a>;
        }
        return <React.Fragment key={i}>{words}</React.Fragment>;
    });
}

export default function DocumentBlocks({ blocks }) {
    return (
        <div className="vol-doc">
            {blocks.map((b, i) => {
                if (b.type === 'heading') {
                    const Tag = `h${Math.min(4, b.level + 1)}`;
                    return <Tag key={i}><Spans spans={b.spans} /></Tag>;
                }
                if (b.type === 'list') {
                    const Tag = b.ordered ? 'ol' : 'ul';
                    return <Tag key={i}>{b.items.map((item, j) => <li key={j}><Spans spans={item} /></li>)}</Tag>;
                }
                return <p key={i}><Spans spans={b.spans} /></p>;
            })}
        </div>
    );
}

DocumentBlocks.propTypes = { blocks: PropTypes.arrayOf(PropTypes.object).isRequired };
