// An alliance's or project's documents, listed on its page; its managers can write one.
import React from 'react';
import PropTypes from 'prop-types';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import api from '../api';

export default function GroupDocuments({ groupId }) {
    const { data } = useQuery({
        queryKey: ['documents', groupId],
        queryFn: () => api.get(`/api/groups/${groupId}/documents`).then((r) => r.data),
        retry: (count, err) => err?.response?.status >= 500 && count < 2,
    });
    if (!data || (!data.documents.length && !data.can_manage)) return null;
    return (
        <div className="ep-aside-section">
            <h4>Documents</h4>
            {data.documents.length > 0 && (
                <ul className="ep-project-list">
                    {data.documents.map((d) => (
                        <li key={d.id}>
                            <Link to={`/document?id=${d.id}`} className="ep-project-link">
                                {d.title}<span className="ep-project-arrow">→</span>
                            </Link>
                        </li>
                    ))}
                </ul>
            )}
            {data.can_manage && <Link className="vol-doc-new" to={`/document?group=${groupId}`}>+ Write a document</Link>}
        </div>
    );
}

GroupDocuments.propTypes = { groupId: PropTypes.string.isRequired };

/** Tick boxes for the documents an opening may attach: [{id, title, group_name}]. */
export function DocumentPicker({ choices, value, onChange }) {
    if (!choices?.length) return null;
    const flip = (id) => onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
    return (
        <fieldset className="vol-ticks">
            <legend>Attach documents (optional)</legend>
            {choices.map((d) => (
                <label key={d.id} className="vol-tick">
                    <input type="checkbox" checked={value.includes(d.id)} onChange={() => flip(d.id)} />
                    <span>{d.title}{d.group_name ? <span className="vol-when"> · {d.group_name}</span> : null}</span>
                </label>
            ))}
        </fieldset>
    );
}

DocumentPicker.propTypes = {
    choices: PropTypes.arrayOf(PropTypes.shape({ id: PropTypes.string, title: PropTypes.string })),
    value: PropTypes.arrayOf(PropTypes.string).isRequired,
    onChange: PropTypes.func.isRequired,
};

/** The documents an opening attaches, as links. */
export function AttachedDocuments({ documents }) {
    if (!documents?.length) return null;
    return (
        <div className="vol-reqs">
            <p className="vol-reqs-lead">Read first</p>
            <ul>
                {documents.map((d) => <li key={d.id}><Link to={`/document?id=${d.id}`}>{d.title}</Link></li>)}
            </ul>
        </div>
    );
}

AttachedDocuments.propTypes = { documents: PropTypes.arrayOf(PropTypes.object) };
