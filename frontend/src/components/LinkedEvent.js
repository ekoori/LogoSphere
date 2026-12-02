// A Help opening's link to an event (docs/plans/2026-12-02-volunteering-design.md, section 6): only a link, shown on
// both pages. Saying going stays on the event; taking up the opening stays an acceptance.
import React from 'react';
import PropTypes from 'prop-types';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import api from '../api';
import { parseServerDate } from '../utils/dates';
import '../styles/Volunteering.css';

function nextText(next) {
    const at = parseServerDate(next.starts_at);
    const when = at ? at.toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) : next.day;
    if (next.spots_left == null) return `Next: ${when}`;
    return `Next: ${when} · ${next.spots_left === 0 ? 'full' : `${next.spots_left} spots left`}`;
}

/** On the opening: the event it links, its next date and spots left. */
export function LinkedEvent({ event }) {
    if (!event) return null;
    return (
        <p className="vol-event-link">
            <span aria-hidden="true">📅 </span>For the event <Link to={`/event?id=${event.id}`}>{event.title}</Link>
            {event.cancelled ? ' (cancelled)' : event.next ? <><br /><span className="evt-soft">{nextText(event.next)}</span></> : ' (over)'}
        </p>
    );
}

LinkedEvent.propTypes = {
    event: PropTypes.shape({
        id: PropTypes.string, title: PropTypes.string, cancelled: PropTypes.bool,
        next: PropTypes.shape({ starts_at: PropTypes.string, day: PropTypes.string, spots_left: PropTypes.number }),
    }),
};

/** Which event a Help opening links: one the poster organises, or none. `current`: the one linked now. */
export function EventPicker({ value, onChange, current, id = 'vol-event' }) {
    const { data } = useQuery({
        queryKey: ['events', 'mine-to-link'],
        queryFn: () => api.get('/api/events').then((r) => r.data.events.filter((e) => e.can_manage && !e.cancelled)),
        retry: (count, err) => err?.response?.status >= 500 && count < 2,
    });
    const choices = [...(data || [])];
    if (current && !choices.some((e) => e.id === current.id)) choices.unshift({ id: current.id, title: current.title });
    if (!choices.length) return null;
    return (
        <div className="vol-reqs-field">
            <label htmlFor={id}>An event it is for (optional)</label>
            <select id={id} value={value || ''} onChange={(e) => onChange(e.target.value || null)}>
                <option value="">None</option>
                {choices.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}
            </select>
            <p className="vol-hint">Only a link: people still say going on the event, and take up the opening here.</p>
        </div>
    );
}

EventPicker.propTypes = {
    value: PropTypes.string,
    onChange: PropTypes.func.isRequired,
    current: PropTypes.shape({ id: PropTypes.string, title: PropTypes.string }),
    id: PropTypes.string,
};
