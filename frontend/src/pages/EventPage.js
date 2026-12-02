// One event: when, where, and who's coming to which date.
import React, { useState } from 'react';
import PropTypes from 'prop-types';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../api';
import { useLogin } from '../App';
import Avatar from '../components/Avatar';
import EntityBanner from '../components/EntityBanner';
import TwoPress from '../components/TwoPress';
import { DemoTag } from '../components/DemoTags';
import { ReportButton } from '../components/Safety';
import { ExactSpot } from '../components/WhereLine';
import {
    ANSWERS, CHECKIN_WORDS, comingText, hasEnded, myCheckinText, organiserMarked, repeatText, selfMarked, spotsText, whenText,
} from '../utils/events';
import { groupHref } from '../utils/returnTo';
import { messagesHref } from '../utils/thread';
import '../styles/EntityPage.css';
import '../styles/Events.css';
import '../styles/Volunteering.css';

const ANSWER_WORD = Object.fromEntries(ANSWERS);
const ROSTER_GROUPS = [['going', 'Going'], ['maybe', 'Maybe'], [null, 'Came without answering'], ['no', 'Can’t']];

/** A date's roster: spots and everyone's answer, for its organisers and those going or maybe. */
function Roster({ event, day, onChanged }) {
    const [open, setOpen] = useState(false);
    const [busy, setBusy] = useState(false);
    const [problem, setProblem] = useState('');
    const client = useQueryClient();
    const key = ['roster', event.id, day];
    const { data, error } = useQuery({
        queryKey: key,
        queryFn: () => api.get(`/api/events/${event.id}/roster`, { params: { day } }).then((r) => r.data),
        enabled: open,
        retry: (count, err) => err?.response?.status >= 500 && count < 2,
    });
    if (!open) {
        return <button type="button" className="evt-link" onClick={() => setOpen(true)}>See the roster</button>;
    }
    const post = async (action, body) => {
        setBusy(true);
        setProblem('');
        try {
            const res = await api.post(`/api/events/${event.id}/${action}`, { day, ...body });
            client.setQueryData(key, res.data);
            onChanged();
        } catch (err) {
            setProblem(err.response?.data?.message || "That didn't work. Please try again.");
        }
        setBusy(false);
    };
    const takeOff = (person) => post('remove', { user: person.id });
    const markCame = (person, came) => post('checkin', { user: person.id, came });
    if (!data) {
        return error
            ? <p className="evt-problem" role="alert">{error.response?.data?.message || "The roster didn't load."}</p>
            : <p className="evt-soft" role="status">Loading the roster…</p>;
    }
    return (
        <div className="vol-roster">
            <p className="vol-reqs-lead">
                Roster{data.spots ? ` · ${data.spots_left} of ${data.spots} spots left` : ''}
            </p>
            {data.people.length === 0 && <p className="evt-soft">Nobody has answered for this date yet.</p>}
            {ROSTER_GROUPS.map(([answer, label]) => {
                const people = data.people.filter((p) => (p.answer ?? null) === answer);
                if (!people.length) return null;
                return (
                    <div key={answer ?? 'came'}>
                        <p className="vol-roster-group">{label} ({people.length})</p>
                        <ul>
                            {people.map((person) => (
                                <li key={person.id}>
                                    <Link to={`/user?id=${person.id}`}>{person.name}</Link>
                                    {person.checkin && <span className="vol-mark">✓ {CHECKIN_WORDS[person.checkin]}</span>}
                                    {data.can_manage && data.checkin_open && (
                                        <button type="button" className="evt-link" disabled={busy}
                                                onClick={() => markCame(person, !organiserMarked(person.checkin))}>
                                            {organiserMarked(person.checkin) ? 'Not here after all' : 'Came'}
                                        </button>
                                    )}
                                    {data.can_manage && (
                                        <TwoPress className="evt-link" label="Take off" disabled={busy}
                                                  confirmLabel={`Take ${person.name} off this date? They are told.`}
                                                  onConfirm={() => takeOff(person)} />
                                    )}
                                </li>
                            ))}
                        </ul>
                    </div>
                );
            })}
            {data.can_manage && data.checkin_open && (
                <WalkIn onAdd={(person) => markCame(person, true)} busy={busy}
                        known={new Set(data.people.map((p) => p.id))} />
            )}
            {problem && <p className="evt-problem" role="alert">{problem}</p>}
        </div>
    );
}

Roster.propTypes = { event: PropTypes.object.isRequired, day: PropTypes.string.isRequired, onChanged: PropTypes.func.isRequired };

/** For organisers while a date takes check-ins: find a member who came without answering. */
function WalkIn({ onAdd, busy, known }) {
    const [q, setQ] = useState('');
    const [found, setFound] = useState(null);
    const look = async (e) => {
        e.preventDefault();
        if (!q.trim()) return;
        try {
            const res = await api.get('/api/search', { params: { q: q.trim(), kinds: 'user', limit: 8 } });
            setFound((res.data.groups.find((g) => g.kind === 'user')?.items || []).filter((p) => !known.has(p.id)));
        } catch {
            setFound([]);
        }
    };
    return (
        <form className="vol-walkin" onSubmit={look}>
            <label htmlFor="vol-walkin-q">Someone came without answering?</label>
            <span className="vol-walkin-row">
                <input id="vol-walkin-q" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Their name" />
                <button type="submit" className="evt-btn" disabled={busy || !q.trim()}>Find</button>
            </span>
            {found && found.length === 0 && <span className="evt-soft">No one by that name who isn&rsquo;t on the roster.</span>}
            {found && found.length > 0 && (
                <ul>
                    {found.map((person) => (
                        <li key={person.id}>
                            {person.name}
                            <button type="button" className="evt-link" disabled={busy}
                                    onClick={() => { onAdd(person); setFound(null); setQ(''); }}>Came</button>
                        </li>
                    ))}
                </ul>
            )}
        </form>
    );
}

WalkIn.propTypes = { onAdd: PropTypes.func.isRequired, busy: PropTypes.bool, known: PropTypes.instanceOf(Set).isRequired };

/** "I'm here", for a date taking check-ins, from whoever said going or maybe or was marked. */
function CheckIn({ event, time, onChanged }) {
    const client = useQueryClient();
    const [busy, setBusy] = useState(false);
    const [problem, setProblem] = useState('');
    const mine = time.my_checkin;
    const here = async (on) => {
        setBusy(true);
        setProblem('');
        try {
            const res = await api.post(`/api/events/${event.id}/checkin`, { day: time.day, here: on });
            client.setQueryData(['roster', event.id, time.day], res.data);
            onChanged();
        } catch (err) {
            setProblem(err.response?.data?.message || "That didn't work. Please try again.");
        }
        setBusy(false);
    };
    return (
        <div className="vol-checkin">
            {mine && <span className="evt-soft">{myCheckinText(mine)} </span>}
            {selfMarked(mine)
                ? <button type="button" className="evt-link" disabled={busy} onClick={() => here(false)}>Take it back</button>
                : <button type="button" className="evt-btn" disabled={busy} onClick={() => here(true)}>I&rsquo;m here</button>}
            {problem && <p className="evt-problem" role="alert">{problem}</p>}
        </div>
    );
}

CheckIn.propTypes = { event: PropTypes.object.isRequired, time: PropTypes.object.isRequired, onChanged: PropTypes.func.isRequired };

function EventDate({ event, time, send, busy, first, onChanged }) {
    const { text, zoneNote } = whenText(time, event.tz);
    const on = !event.cancelled && !time.skipped && !hasEnded(time);
    const coming = comingText(time);
    const spots = spotsText(event.spots, time);
    const full = event.spots && time.spots_left === 0;
    const inIt = ['going', 'maybe'].includes(time.my_answer);

    return (
        <li className={`evt-date${time.skipped ? ' is-skipped' : ''}${first ? ' is-first' : ''}`}>
            <p className="evt-date-when">
                <strong>{text}</strong>
                {zoneNote && <span className="evt-soft"> ({zoneNote})</span>}
                {time.skipped && <span className="evt-flag">Not on</span>}
                {spots && !time.skipped && <span className={full ? 'evt-flag' : 'evt-soft'}> {spots}</span>}
            </p>
            {on && (
                <div className="evt-answers" role="group" aria-label={`Are you coming, ${text}?`}>
                    {ANSWERS.map(([key, label]) => {
                        const mine = time.my_answer === key;
                        return (
                            <button key={key} type="button" className={`evt-answer${mine ? ' is-on' : ''}`} aria-pressed={mine}
                                    disabled={busy || (key === 'going' && full && !mine)}
                                    title={key === 'going' && full && !mine ? 'This date is full; you can say maybe.' : undefined}
                                    onClick={() => send('reply', { day: time.day, answer: mine ? null : key })}>
                                {label}
                            </button>
                        );
                    })}
                </div>
            )}
            {coming && (
                <details className="evt-people" open={first || undefined}>
                    <summary>{coming}</summary>
                    <ul>
                        {time.people.map((person) => (
                            <li key={person.id}>
                                <Link to={`/user?id=${person.id}`}>
                                    <Avatar userId={person.id} name={person.name} size={26} />
                                    {person.name}
                                </Link>
                                {person.answer === 'maybe' && <span className="evt-soft"> {ANSWER_WORD.maybe.toLowerCase()}</span>}
                            </li>
                        ))}
                    </ul>
                </details>
            )}
            {time.checkin_open && (inIt || time.my_checkin || event.can_manage) && (
                <CheckIn event={event} time={time} onChanged={onChanged} />
            )}
            {!time.skipped && (event.can_manage || inIt || time.my_checkin) && (
                <Roster event={event} day={time.day} onChanged={onChanged} />
            )}
            {event.can_manage && !event.cancelled && event.repeats !== 'never' && !hasEnded(time) && (
                time.skipped ? (
                    <button type="button" className="evt-link" disabled={busy}
                            onClick={() => send('cancel', { day: time.day, cancelled: false })}>
                        It&rsquo;s on after all
                    </button>
                ) : (
                    <TwoPress className="evt-link" label="Cancel this date" confirmLabel="Really cancel this date?" disabled={busy}
                              onConfirm={() => send('cancel', { day: time.day })} />
                )
            )}
        </li>
    );
}

EventDate.propTypes = {
    event: PropTypes.object.isRequired,
    time: PropTypes.object.isRequired,
    send: PropTypes.func.isRequired,
    busy: PropTypes.bool,
    first: PropTypes.bool,
    onChanged: PropTypes.func.isRequired,
};

export default function EventPage() {
    const [params] = useSearchParams();
    const id = params.get('id');
    const { state } = useLocation();
    const { userId } = useLogin();
    const client = useQueryClient();
    const [busy, setBusy] = useState(false);
    const [problem, setProblem] = useState('');

    const { data: event, error, refetch } = useQuery({
        queryKey: ['event', id],
        queryFn: () => api.get(`/api/events/${id}`).then((r) => r.data),
        enabled: !!id,
        retry: (count, err) => err?.response?.status >= 500 && count < 2,
    });

    if (!event) {
        const missing = !id || error?.response?.status === 404;
        return (
            <div className="evt-page">
                {!error && id ? <p className="evt-soft" role="status">Loading…</p> : (
                    <p className="empty-state">
                        {missing
                            ? <>That event isn&rsquo;t there, or is only for a sphere you aren&rsquo;t in. <Link to="/events">See what&rsquo;s on</Link></>
                            : <>The event didn&rsquo;t load. <button type="button" className="evt-btn" onClick={() => refetch()}>Try again</button></>}
                    </p>
                )}
            </div>
        );
    }

    const send = async (action, body) => {
        setBusy(true);
        setProblem('');
        try {
            const { data } = await api.post(`/api/events/${event.id}/${action}`, body);
            client.setQueryData(['event', id], data);
            client.invalidateQueries({ queryKey: ['events'] });
        } catch (err) {
            setProblem(err.response?.data?.message || "That didn't save. Please try again.");
        }
        setBusy(false);
    };

    // A picture just changed mustn't be the browser's older copy.
    const picture = event.has_image
        ? `/api/events/${event.id}/image${state?.pictureAt ? `?v=${state.pictureAt}` : ''}`
        : undefined;

    return (
        <div className="evt-page evt-page--one">
            <EntityBanner kind="event" imageUrl={picture} isAi={!!event.image_is_ai}>
                <div className="ep-meta-row">
                    <span className="ep-eyebrow">Event</span>
                    {event.is_demo && <DemoTag />}
                    {event.cancelled && <span className="ep-status-badge">Cancelled</span>}
                    {!event.cancelled && event.over && <span className="ep-status-badge">It&rsquo;s over</span>}
                    {event.host
                        ? <Link className="ep-sphere-chip" to={groupHref(event.host)}>{event.host.name}</Link>
                        : <span className="ep-location-chip">For everyone</span>}
                    {event.location && <span className="ep-location-chip">{event.location}</span>}
                    {event.distance && <span className="ep-location-chip">{event.distance.text}</span>}
                </div>
                <h1 className="ep-title">{event.title}</h1>
                {event.repeats !== 'never' && (
                    <p className="ep-description">
                        {repeatText(event.repeats, event.starts.slice(0, 10))}
                        {event.until && `, until ${event.until}`}
                    </p>
                )}
            </EntityBanner>

            {state?.note && <p className="evt-problem" role="status">{state.note}</p>}
            {event.description && <p className="evt-about">{event.description}</p>}
            <ExactSpot point={event.point} />

            <h2>{event.repeats === 'never' ? 'When' : 'The next dates'}</h2>
            {problem && <p className="evt-problem" role="alert">{problem}</p>}
            <ul className="evt-dates">
                {event.times.map((time, i) => (
                    <EventDate key={time.day} event={event} time={time} send={send} busy={busy} first={i === 0}
                               onChanged={() => client.invalidateQueries({ queryKey: ['event', id] })} />
                ))}
            </ul>
            {event.openings?.length > 0 && (
                <div className="vol-reqs">
                    <p className="vol-reqs-lead">Openings for this event</p>
                    <ul>
                        {event.openings.map((o) => <li key={o.id}><Link to={`/opening?id=${o.id}`}>{o.title}</Link></li>)}
                    </ul>
                </div>
            )}
            {!event.cancelled && !event.over && (
                <p className="evt-soft">
                    {event.host ? 'Whoever can see this event sees who’s coming.' : 'Every signed-in member can see this event, and who’s coming.'}
                </p>
            )}

            <div className="evt-foot">
                {event.creator && (
                    <span className="evt-soft">Put on by <Link to={`/user?id=${event.creator.id}`}>{event.creator.name}</Link></span>
                )}
                {event.can_manage && !event.cancelled && (
                    <>
                        <Link className="evt-btn" to={`/event-edit?id=${event.id}`}>Change it</Link>
                        <TwoPress className="evt-btn" label={event.repeats === 'never' ? 'Cancel the event' : 'Cancel all dates'}
                                  confirmLabel="Really cancel it? Those coming are told." disabled={busy}
                                  onConfirm={() => send('cancel', {})} />
                    </>
                )}
                {event.creator && String(event.creator.id) !== String(userId) && (
                    <>
                        <Link className="evt-btn" to={messagesHref(event.creator.id, { kind: 'event', id: event.id })}>
                            Message {event.creator.name}
                        </Link>
                        <ReportButton report={{ kind: 'event', id: event.id }} label="Report this event" />
                    </>
                )}
            </div>
        </div>
    );
}
