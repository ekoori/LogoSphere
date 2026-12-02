import React from 'react';
import PropTypes from 'prop-types';
import { Link } from 'react-router-dom';
import { formatServerDate } from '../utils/dates';
import '../styles/Volunteering.css';

/** The poster's side: a few lines whoever takes it up ticks first. */
export function RequirementsField({ value, onChange, id = 'vol-reqs' }) {
    return (
        <div className="vol-reqs-field">
            <label htmlFor={id}>Anything to tick first? (optional)</label>
            <textarea id={id} rows={3} value={value} onChange={(e) => onChange(e.target.value)}
                      placeholder={'One per line, like:\n18 or older\nBring gloves'} />
            <p className="vol-hint">
                Whoever takes it up ticks each one. A tick is their own word: LogoSphere doesn't check it.
            </p>
        </div>
    );
}

RequirementsField.propTypes = { value: PropTypes.string, onChange: PropTypes.func.isRequired, id: PropTypes.string };

/** Tick boxes, one per item; `ticked` is the list of items ticked; `documents`: an item's linked document by its words. */
export function TickList({ items, ticked, onChange, disabled = false, lead = 'Tick each one first', documents = {} }) {
    const flip = (item) => onChange(ticked.includes(item) ? ticked.filter((t) => t !== item) : [...ticked, item]);
    return (
        <fieldset className="vol-ticks" disabled={disabled}>
            <legend>{lead}</legend>
            {items.map((item) => (
                <label key={item} className="vol-tick">
                    <input type="checkbox" checked={ticked.includes(item)} onChange={() => flip(item)} />
                    <span>
                        {item}
                        {documents[item] && (
                            <> · <Link to={`/document?id=${documents[item].id}`}>{documents[item].title || 'Read it'}</Link></>
                        )}
                    </span>
                </label>
            ))}
            <p className="vol-hint">Your tick is your word. LogoSphere doesn't check it.</p>
        </fieldset>
    );
}

TickList.propTypes = {
    items: PropTypes.arrayOf(PropTypes.string).isRequired,
    ticked: PropTypes.arrayOf(PropTypes.string).isRequired,
    onChange: PropTypes.func.isRequired,
    disabled: PropTypes.bool,
    lead: PropTypes.string,
    documents: PropTypes.objectOf(PropTypes.shape({ id: PropTypes.string, title: PropTypes.string })),
};

/** What an opening asks, for whoever reads it. */
export function RequirementsList({ items }) {
    if (!items?.length) return null;
    return (
        <div className="vol-reqs">
            <p className="vol-reqs-lead">Asked of whoever takes it up</p>
            <ul>{items.map((i) => <li key={i}>{i}</li>)}</ul>
        </div>
    );
}

RequirementsList.propTypes = { items: PropTypes.arrayOf(PropTypes.string) };

/** What someone ticked (words as they were then, and when), and what is still to tick. */
export function TicksShown({ ticks, missing = [], who }) {
    if (!ticks?.length && !missing.length) return null;
    return (
        <div className="vol-ticked">
            {ticks?.length > 0 && (
                <ul aria-label={who ? `What ${who} ticked` : 'What was ticked'}>
                    {ticks.map((t) => (
                        <li key={t.words}>
                            <span aria-hidden="true">✓</span> {t.words}
                            {t.ticked_at && <span className="vol-when"> · {formatServerDate(t.ticked_at, { year: false })}</span>}
                        </li>
                    ))}
                </ul>
            )}
            {missing.length > 0 && (
                <p className="vol-missing">Not ticked yet: {missing.join('; ')}</p>
            )}
        </div>
    );
}

TicksShown.propTypes = {
    ticks: PropTypes.arrayOf(PropTypes.shape({ words: PropTypes.string, ticked_at: PropTypes.string })),
    missing: PropTypes.arrayOf(PropTypes.string),
    who: PropTypes.string,
};
