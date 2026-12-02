import React from 'react';
import PropTypes from 'prop-types';
import { KINDS, TIME_MAX, TIME_PICKS, kindChoice } from '../utils/kinds';
import '../styles/Volunteering.css';

/** "What is it?": time and help, a thing to give, a thing to lend. */
export function KindPicker({ type, value, onChange, name = 'kind' }) {
    return (
        <fieldset className="vol-kinds">
            <legend>What is it?</legend>
            <div className="vol-kind-row">
                {KINDS.map((k) => (
                    <label key={k} className={`vol-kind${value === k ? ' vol-kind--on' : ''}`}>
                        <input type="radio" name={name} value={k} checked={value === k} onChange={() => onChange(k)} />
                        {kindChoice(k, type)}
                    </label>
                ))}
            </div>
        </fieldset>
    );
}

KindPicker.propTypes = {
    type: PropTypes.string,
    value: PropTypes.string,
    onChange: PropTypes.func.isRequired,
    name: PropTypes.string,
};

/** Help only: about how much time, in words, with a few quick picks. */
export function TimeCommitment({ value, onChange, id = 'vol-time' }) {
    return (
        <div className="vol-time-field">
            <label htmlFor={id}>How much time? (optional)</label>
            <input id={id} type="text" maxLength={TIME_MAX} value={value || ''} placeholder="About 2 h a week"
                   onChange={(e) => onChange(e.target.value)} />
            <div className="vol-picks">
                {TIME_PICKS.map((p) => (
                    <button type="button" key={p} className="vol-pick" aria-pressed={value === p} onClick={() => onChange(p)}>
                        {p}
                    </button>
                ))}
            </div>
        </div>
    );
}

TimeCommitment.propTypes = {
    value: PropTypes.string,
    onChange: PropTypes.func.isRequired,
    id: PropTypes.string,
};

/** How much time a help opening takes, as a card or page shows it. */
export function TimeLine({ text }) {
    if (!text) return null;
    return <div className="vol-time"><span aria-hidden="true">⏱</span> {text}</div>;
}

TimeLine.propTypes = { text: PropTypes.string };
