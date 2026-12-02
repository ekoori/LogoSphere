// An alliance's or project's checklists (app/routes/checklists.py): listed on its page, made and changed on its
// management page, carried by its openings; and, for its managers, who ticked what.
import React, { useState } from 'react';
import PropTypes from 'prop-types';
import { Link } from 'react-router-dom';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../api';
import TwoPress from './TwoPress';
import { TicksShown } from './Requirements';
import { checklistItems, REQ_MAX, REQ_WORDS } from '../utils/requirements';
import { formatServerDate } from '../utils/dates';
import '../styles/Events.css';
import '../styles/Volunteering.css';

const TITLE_MAX = 120;
const said = (err, fallback) => err.response?.data?.message || fallback;
const retry = (count, err) => err?.response?.status >= 500 && count < 2;

const itemShape = PropTypes.shape({
    words: PropTypes.string, document_id: PropTypes.string, document_title: PropTypes.string,
});
const checklistShape = PropTypes.shape({
    id: PropTypes.string, title: PropTypes.string, group_name: PropTypes.string, items: PropTypes.arrayOf(itemShape),
});

export function useChecklists(groupId) {
    return useQuery({
        queryKey: ['checklists', groupId],
        queryFn: () => api.get(`/api/groups/${groupId}/checklists`).then((r) => r.data),
        enabled: !!groupId,
        retry,
    });
}

function useDocuments(groupId) {
    return useQuery({
        queryKey: ['documents', groupId],
        queryFn: () => api.get(`/api/groups/${groupId}/documents`).then((r) => r.data),
        enabled: !!groupId,
        retry,
    });
}

/** A checklist's items, a linked document as a link. */
export function ChecklistItems({ items }) {
    return (
        <ul className="vol-checklist-items">
            {items.map((item) => (
                <li key={item.words}>
                    {item.words}
                    {item.document_id && (
                        <> · <Link to={`/document?id=${item.document_id}`}>{item.document_title || 'Read it'}</Link></>
                    )}
                </li>
            ))}
        </ul>
    );
}

ChecklistItems.propTypes = { items: PropTypes.arrayOf(itemShape).isRequired };

/** On the group's page: its checklists, their items folded away. */
export default function GroupChecklists({ groupId, manageHref }) {
    const { data } = useChecklists(groupId);
    if (!data || (!data.checklists.length && !data.can_manage)) return null;
    return (
        <div className="ep-aside-section">
            <h4>Checklists</h4>
            {data.checklists.map((c) => (
                <details key={c.id} className="vol-checklist">
                    <summary>{c.title}</summary>
                    <ChecklistItems items={c.items} />
                </details>
            ))}
            {data.can_manage && (
                <Link className="vol-doc-new" to={manageHref}>
                    {data.checklists.length ? 'Change the checklists' : '+ Make a checklist'}
                </Link>
            )}
        </div>
    );
}

GroupChecklists.propTypes = { groupId: PropTypes.string.isRequired, manageHref: PropTypes.string.isRequired };

/** On an opening, for whoever reads it: the checklist it carries. */
export function ChecklistShown({ checklist }) {
    if (!checklist) return null;
    return (
        <div className="vol-reqs">
            <p className="vol-reqs-lead">
                {checklist.group_name ? `${checklist.group_name}’s checklist` : 'Checklist'}: {checklist.title}
            </p>
            <ChecklistItems items={checklist.items} />
        </div>
    );
}

ChecklistShown.propTypes = { checklist: checklistShape };

/** Which of its group's checklists an opening carries: [{id, title, group_name}]. Nothing when there are none. */
export function ChecklistPicker({ choices, value, onChange, id = 'vol-checklist' }) {
    if (!choices?.length) return null;
    return (
        <div className="vol-reqs-field">
            <label htmlFor={id}>A checklist to tick too (optional)</label>
            <select id={id} value={value || ''} onChange={(e) => onChange(e.target.value || null)}>
                <option value="">None</option>
                {choices.map((c) => (
                    <option key={c.id} value={c.id}>{c.title}{c.group_name ? ` · ${c.group_name}` : ''}</option>
                ))}
            </select>
        </div>
    );
}

ChecklistPicker.propTypes = {
    choices: PropTypes.arrayOf(PropTypes.shape({ id: PropTypes.string, title: PropTypes.string })),
    value: PropTypes.string,
    onChange: PropTypes.func.isRequired,
    id: PropTypes.string,
};

const blankRow = () => ({ words: '', documentId: '' });

function ChecklistForm({ groupId, checklist, documents, onDone, onCancel }) {
    const client = useQueryClient();
    const [title, setTitle] = useState(checklist?.title || '');
    const [rows, setRows] = useState(() => (checklist
        ? checklist.items.map((i) => ({ words: i.words, documentId: i.document_id || '' }))
        : [blankRow()]));
    const [busy, setBusy] = useState(false);
    const [problem, setProblem] = useState('');
    const setRow = (n, change) => setRows(rows.map((row, i) => (i === n ? { ...row, ...change } : row)));
    const items = checklistItems(rows);

    const save = async (e) => {
        e.preventDefault();
        setBusy(true);
        setProblem('');
        try {
            const body = { title, items };
            if (checklist) await api.patch(`/api/checklists/${checklist.id}`, body);
            else await api.post(`/api/groups/${groupId}/checklists`, body);
            await client.invalidateQueries({ queryKey: ['checklists', groupId] });
            onDone();
        } catch (err) {
            setProblem(said(err, "That didn't save. Please try again."));
            setBusy(false);
        }
    };

    return (
        <form className="vol-doc-form vol-checklist-form" onSubmit={save}>
            <label className="evt-field">
                Title
                <input value={title} maxLength={TITLE_MAX} autoFocus placeholder="Before a working bee"
                       onChange={(e) => setTitle(e.target.value)} />
            </label>
            <fieldset className="vol-checklist-rows">
                <legend>What to tick</legend>
                {rows.map((row, n) => (
                    // eslint-disable-next-line react/no-array-index-key -- rows have no ids; they move only by removal
                    <div key={n} className="vol-checklist-row">
                        <input aria-label={`Item ${n + 1}`} value={row.words} maxLength={REQ_WORDS}
                               placeholder={n === 0 ? '18 or older' : 'Another thing to tick'}
                               onChange={(e) => setRow(n, { words: e.target.value })} />
                        {documents.length > 0 && (
                            <select aria-label={`Document for item ${n + 1}`} value={row.documentId}
                                    onChange={(e) => setRow(n, { documentId: e.target.value })}>
                                <option value="">No document</option>
                                {documents.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
                            </select>
                        )}
                        {rows.length > 1 && (
                            <button type="button" className="evt-link" aria-label={`Remove item ${n + 1}`}
                                    onClick={() => setRows(rows.filter((_, i) => i !== n))}>✕</button>
                        )}
                    </div>
                ))}
                {rows.length < REQ_MAX && (
                    <button type="button" className="evt-link" onClick={() => setRows([...rows, blankRow()])}>
                        + Another item
                    </button>
                )}
            </fieldset>
            <p className="evt-soft">
                An item may link one of the group&rsquo;s documents (&ldquo;I&rsquo;ve read the safety note&rdquo;).
                Whoever takes up an opening carrying this ticks each item; their tick is their own word, and
                LogoSphere doesn&rsquo;t check it.
            </p>
            {problem && <p className="evt-problem" role="alert">{problem}</p>}
            <div className="vol-doc-actions">
                <button type="submit" className="evt-btn evt-btn--main" disabled={busy || !title.trim() || !items.length}>
                    {busy ? 'Saving…' : 'Save'}
                </button>
                <button type="button" className="evt-btn" disabled={busy} onClick={onCancel}>Cancel</button>
            </div>
        </form>
    );
}

ChecklistForm.propTypes = {
    groupId: PropTypes.string.isRequired,
    checklist: checklistShape,
    documents: PropTypes.arrayOf(PropTypes.shape({ id: PropTypes.string, title: PropTypes.string })).isRequired,
    onDone: PropTypes.func.isRequired,
    onCancel: PropTypes.func.isRequired,
};

/** The management page's tab: make, change and remove the group's checklists. */
export function ManageChecklists({ groupId }) {
    const client = useQueryClient();
    const { data, error, refetch } = useChecklists(groupId);
    const { data: docs } = useDocuments(groupId);
    const [editing, setEditing] = useState(null);       // 'new', or the id of the one being changed
    const [problem, setProblem] = useState('');
    const documents = docs?.documents || [];

    if (!data) {
        return error
            ? <p className="empty-state">The checklists didn&rsquo;t load. <button type="button" className="evt-btn" onClick={() => refetch()}>Try again</button></p>
            : <p className="evt-soft" role="status">Loading…</p>;
    }
    const remove = async (id) => {
        setProblem('');
        try {
            await api.delete(`/api/checklists/${id}`);
            await client.invalidateQueries({ queryKey: ['checklists', groupId] });
        } catch (err) {
            setProblem(said(err, "That didn't remove it. Please try again."));
        }
    };
    const done = () => setEditing(null);

    return (
        <div className="vol-checklists">
            {data.checklists.length === 0 && editing !== 'new' && (
                <p className="evt-soft">
                    No checklists yet. Make one for what everyone should tick before they help, and put it on the
                    group&rsquo;s openings.
                </p>
            )}
            {data.checklists.map((c) => (editing === c.id
                ? <ChecklistForm key={c.id} groupId={groupId} checklist={c} documents={documents} onDone={done} onCancel={done} />
                : (
                    <div key={c.id} className="vol-checklist-card">
                        <h4>{c.title}</h4>
                        <ChecklistItems items={c.items} />
                        {data.can_manage && (
                            <div className="vol-doc-actions">
                                <button type="button" className="evt-btn" onClick={() => setEditing(c.id)}>Change it</button>
                                <TwoPress className="evt-link" label="Remove"
                                          confirmLabel="Really remove it? Openings stop asking for it."
                                          onConfirm={() => remove(c.id)} />
                            </div>
                        )}
                    </div>
                )))}
            {problem && <p className="evt-problem" role="alert">{problem}</p>}
            {data.can_manage && (editing === 'new'
                ? <ChecklistForm groupId={groupId} documents={documents} onDone={done} onCancel={done} />
                : <button type="button" className="evt-btn evt-btn--main" onClick={() => setEditing('new')}>+ Make a checklist</button>)}
        </div>
    );
}

ManageChecklists.propTypes = { groupId: PropTypes.string.isRequired };

/** The management page's tab: who ticked the group's checklists, newest first. */
export function GroupTicks({ groupId }) {
    const { data, error, refetch, fetchNextPage, hasNextPage, isFetchingNextPage } = useInfiniteQuery({
        queryKey: ['group-ticks', groupId],
        queryFn: ({ pageParam }) => api.get(`/api/groups/${groupId}/ticks`, { params: pageParam ? { before: pageParam } : {} })
            .then((r) => r.data),
        initialPageParam: null,
        getNextPageParam: (last) => last.next || undefined,
        retry,
    });
    if (!data) {
        return error
            ? <p className="empty-state">The ticks didn&rsquo;t load. <button type="button" className="evt-btn" onClick={() => refetch()}>Try again</button></p>
            : <p className="evt-soft" role="status">Loading…</p>;
    }
    const rows = data.pages.flatMap((page) => page.ticks);
    return (
        <div className="vol-group-ticks">
            <p className="evt-soft">
                Each time someone took up an opening that carries one of these checklists: what they ticked, and
                when. A tick is their own word; LogoSphere doesn&rsquo;t check it.
            </p>
            {rows.length === 0 && <p className="evt-soft">Nobody has ticked one yet.</p>}
            <ul className="vol-tick-rows">
                {rows.map((row) => (
                    <li key={row.take_part_id}>
                        <p className="vol-tick-who">
                            <Link to={`/user?id=${row.person.id}`}>{row.person.name}</Link>
                            {' · '}
                            {row.opening.title
                                ? <Link to={`/opening?id=${row.opening.id}`}>{row.opening.title}</Link>
                                : 'an opening no longer there'}
                            <span className="vol-when"> · {formatServerDate(row.made_at)}</span>
                        </p>
                        <TicksShown ticks={row.ticks} who={row.person.name} />
                    </li>
                ))}
            </ul>
            {hasNextPage && (
                <button type="button" className="evt-btn" disabled={isFetchingNextPage} onClick={() => fetchNextPage()}>
                    {isFetchingNextPage ? 'Loading…' : 'More'}
                </button>
            )}
        </div>
    );
}

GroupTicks.propTypes = { groupId: PropTypes.string.isRequired };
