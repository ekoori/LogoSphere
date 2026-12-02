// One of an alliance's or project's documents (app/routes/documents.py): read it, an older version of it, or,
// for who runs the group, write a new one, change it or remove it.
//   /document?id=<id>[&version=<n>]     read
//   /document?group=<group id>          write a new one for that group
import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../api';
import DocumentBlocks from '../components/DocumentBlocks';
import TwoPress from '../components/TwoPress';
import { formatServerDate } from '../utils/dates';
import { groupHref } from '../utils/returnTo';
import '../styles/Events.css';
import '../styles/Volunteering.css';

const TITLE_MAX = 120;
const BODY_MAX = 20000;
const said = (err, fallback) => err.response?.data?.message || fallback;

function DocumentForm({ start, busy, problem, onSave, onCancel }) {
    const [title, setTitle] = useState(start.title);
    const [body, setBody] = useState(start.body);
    return (
        <form className="vol-doc-form" onSubmit={(e) => { e.preventDefault(); onSave({ title, body }); }}>
            <label className="evt-field">
                Title
                <input value={title} maxLength={TITLE_MAX} autoFocus onChange={(e) => setTitle(e.target.value)} />
            </label>
            <label className="evt-field">
                The words
                <textarea value={body} maxLength={BODY_MAX} onChange={(e) => setBody(e.target.value)} />
            </label>
            <p className="evt-soft">
                A little formatting: <code># Heading</code>, <code>- a list</code>, <code>1. steps</code>,{' '}
                <code>**bold**</code>, <code>[words](https://…)</code>. A blank line starts a new paragraph.
                Every save is kept as a version.
            </p>
            {problem && <p className="evt-problem" role="alert">{problem}</p>}
            <div className="vol-doc-actions">
                <button type="submit" className="evt-btn evt-btn--main" disabled={busy || !title.trim() || !body.trim()}>
                    {busy ? 'Saving…' : 'Save'}
                </button>
                <button type="button" className="evt-btn" disabled={busy} onClick={onCancel}>Cancel</button>
            </div>
        </form>
    );
}

export default function DocumentPage() {
    const [params] = useSearchParams();
    const id = params.get('id');
    const groupId = params.get('group');
    const version = params.get('version');
    const navigate = useNavigate();
    const client = useQueryClient();
    const [editing, setEditing] = useState(false);
    const [busy, setBusy] = useState(false);
    const [problem, setProblem] = useState('');
    useEffect(() => { setEditing(false); setProblem(''); }, [id, version]);

    const { data, error, refetch } = useQuery({
        queryKey: ['document', id, version],
        queryFn: () => api.get(`/api/documents/${id}${version ? `?version=${version}` : ''}`).then((r) => r.data),
        enabled: !!id,
        retry: (count, err) => err?.response?.status >= 500 && count < 2,
    });

    const save = async (fields) => {
        setBusy(true);
        setProblem('');
        try {
            const res = id ? await api.patch(`/api/documents/${id}`, fields)
                : await api.post(`/api/groups/${groupId}/documents`, fields);
            client.invalidateQueries({ queryKey: ['document', res.data.document.id] });
            client.invalidateQueries({ queryKey: ['documents', res.data.document.group_id] });
            setEditing(false);
            navigate(`/document?id=${res.data.document.id}`, { replace: !id });
        } catch (err) {
            setProblem(said(err, "That didn't save. Please try again."));
        }
        setBusy(false);
    };

    if (!id && groupId) {
        return (
            <div className="evt-page evt-page--form">
                <h1>New document</h1>
                <DocumentForm start={{ title: '', body: '' }} busy={busy} problem={problem} onSave={save}
                              onCancel={() => navigate(-1)} />
            </div>
        );
    }

    if (!data) {
        const missing = !id || error?.response?.status === 404;
        return (
            <div className="evt-page">
                {!error && id ? <p className="evt-soft" role="status">Loading…</p> : (
                    <p className="empty-state">
                        {missing
                            ? <>That document isn&rsquo;t there, or is only for a sphere you aren&rsquo;t in.</>
                            : <>The document didn&rsquo;t load. <button type="button" className="evt-btn" onClick={() => refetch()}>Try again</button></>}
                    </p>
                )}
            </div>
        );
    }

    const { document: doc, group, versions, can_manage: canManage } = data;
    const old = doc.version !== doc.latest_version;
    const remove = async () => {
        setBusy(true);
        setProblem('');
        try {
            await api.delete(`/api/documents/${doc.id}`);
            client.invalidateQueries({ queryKey: ['documents', doc.group_id] });
            navigate(groupHref(group) || '/', { replace: true });
        } catch (err) {
            setProblem(said(err, "That didn't remove it. Please try again."));
            setBusy(false);
        }
    };

    return (
        <div className="evt-page evt-page--form">
            {group && <p className="evt-soft"><Link to={groupHref(group)}>{group.name}</Link> · document</p>}
            {editing ? (
                <DocumentForm start={doc} busy={busy} problem={problem} onSave={save} onCancel={() => setEditing(false)} />
            ) : (
                <>
                    <h1>{doc.title}</h1>
                    <p className="vol-doc-meta">
                        Version {doc.version}, {formatServerDate(doc.made_at)}
                        {doc.made_by_name && <> · {doc.made_by_name}</>}
                    </p>
                    {old && (
                        <p className="vol-doc-old">
                            An older version. <Link to={`/document?id=${doc.id}`}>Read the latest</Link>
                        </p>
                    )}
                    <DocumentBlocks blocks={doc.blocks} />
                    {problem && <p className="evt-problem" role="alert">{problem}</p>}
                    {canManage && !old && (
                        <div className="vol-doc-actions">
                            <button type="button" className="evt-btn" disabled={busy} onClick={() => setEditing(true)}>Change it</button>
                            <TwoPress className="evt-link" label="Remove" disabled={busy}
                                      confirmLabel="Really remove it? Ticks that named it keep their words." onConfirm={remove} />
                        </div>
                    )}
                    {versions.length > 1 && (
                        <div className="vol-doc-versions">
                            Versions
                            <ul>
                                {versions.map((v) => (
                                    <li key={v.version}>
                                        {v.version === doc.version
                                            ? <strong>{v.version}, {formatServerDate(v.made_at, { year: false })}</strong>
                                            : <Link to={`/document?id=${doc.id}&version=${v.version}`}>
                                                {v.version}, {formatServerDate(v.made_at, { year: false })}
                                            </Link>}
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}
                </>
            )}
        </div>
    );
}
