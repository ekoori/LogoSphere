// EntityManagement — /sphere-management, /alliance-management,
// /project-management. One console replaces the three. Every control here
// persists: name and description (PATCH), join policy (PATCH), and for
// spheres the sandbox/public governance flags. The old voting / receipt-
// verification selects that only pretended to save are gone until the
// features exist.
import React, { useEffect, useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import PropTypes from 'prop-types';
import api from '../api';
import { useLogin } from '../App';
import { useEntity, useInvalidate, KIND_PATH, ID_KEY } from '../utils/queries';
import { usePermissions } from '../utils/usePermissions';
import TabSelector from '../components/TabSelector';
import EntityValueGraph from '../components/EntityValueGraph';
import EntityBanner from '../components/EntityBanner';
import LinkedText from '../components/LinkedText';
import { splitLead } from '../utils/textLinks';
import { MoreInAdvanced } from '../components/UiMode';
import MembersList from '../components/MembersList';
import { GroupTicks, ManageChecklists } from '../components/Checklists';
import { useSimple } from '../utils/useSimple';
import { usePlace } from '../utils/usePlace';
import PlaceFields from '../components/PlaceFields';
import '../styles/AllianceManagement.css';
import '../styles/EntityPage.css';

const NOUN = { sphere: 'Sphere', alliance: 'Alliance', project: 'Project' };
const MANAGER_WORD = { sphere: 'an admin', alliance: 'a Lead or Board member', project: 'a manager' };
const PEOPLE_TAB = { sphere: 'Members', alliance: 'Members', project: 'Contributors' };

export default function EntityManagement({ kind }) {
    const simple = useSimple();
    const [params] = useSearchParams();
    const id = params.get('id');
    const { userId, isPlatformAdmin } = useLogin();
    const invalidate = useInvalidate();
    const { data: entity, isLoading } = useEntity(kind, id);
    const perms = usePermissions(kind, entity);
    const place = usePlace(KIND_PATH[kind], perms.canManage ? id : null);

    const [activeTab, setActiveTab] = useState(params.get('tab') || 'governance');
    const [name, setName] = useState('');
    const [description, setDescription] = useState('');
    const [joinPolicy, setJoinPolicy] = useState('open');
    const [decisionPolicy, setDecisionPolicy] = useState('majority');
    const [pmPolicy, setPmPolicy] = useState('single-pm');
    const [confirmPolicy, setConfirmPolicy] = useState('board');
    const [phase, setPhase] = useState('ongoing');
    const [isSandbox, setIsSandbox] = useState(false);
    const [isPublic, setIsPublic] = useState(false);
    const [linkPolicy, setLinkPolicy] = useState('anyone');
    const [saving, setSaving] = useState(false);
    const [note, setNote] = useState(null);
    const [imgVersion, setImgVersion] = useState(0);

    // Seed the form from the entity whenever it (re)loads.
    useEffect(() => {
        if (!entity) return;
        setName(entity.name || '');
        setDescription(entity.description || '');
        setJoinPolicy(entity.join_policy || 'open');
        setDecisionPolicy(entity.decision_policy || 'majority');
        setPmPolicy(entity.pm_policy || 'single-pm');
        setConfirmPolicy(entity.confirm_policy || 'board');
        setPhase(entity.phase || 'ongoing');
        setIsSandbox(!!entity.is_sandbox);
        setIsPublic(!!entity.is_public);
        setLinkPolicy(entity.link_policy || 'anyone');
    }, [entity]);

    if (isLoading) return <div className="ep-loading">Loading…</div>;
    if (!entity) return <div className="ep-page"><p className="ep-not-found">{NOUN[kind]} not found.</p></div>;

    const eid = entity[ID_KEY[kind]] || entity.id;
    if (!perms.canManage) {
        return (
            <div className="ep-page">
                <p className="ep-not-found">
                    Only {MANAGER_WORD[kind]} can manage this {kind}.{' '}
                    <Link to={`/${kind}?id=${eid}`}>Back to {entity.name}</Link>
                </p>
            </div>
        );
    }

    const path = KIND_PATH[kind];

    const saveGovernance = async (e) => {
        e.preventDefault();
        if (place.problem) { setNote({ ok: false, text: place.problem }); return; }
        setSaving(true);
        setNote(null);
        try {
            const body = {};
            if (name.trim() !== entity.name) body.name = name.trim();
            if ((description || '').trim() !== (entity.description || '')) body.description = description.trim();
            if (joinPolicy !== (entity.join_policy || 'open')) body.join_policy = joinPolicy;
            if (decisionPolicy !== (entity.decision_policy || 'majority')) body.decision_policy = decisionPolicy;
            if (kind === 'alliance' && pmPolicy !== (entity.pm_policy || 'single-pm')) body.pm_policy = pmPolicy;
            if (kind === 'alliance' && confirmPolicy !== (entity.confirm_policy || 'board')) body.confirm_policy = confirmPolicy;
            if (kind === 'project' && phase !== (entity.phase || 'ongoing')) body.phase = phase;
            if (kind === 'sphere' && linkPolicy !== (entity.link_policy || 'anyone')) body.link_policy = linkPolicy;
            if (Object.keys(body).length) await api.patch(`/api/${path}/${eid}`, body);
            if (kind === 'sphere') {
                const gov = { is_public: isPublic };
                if (isPlatformAdmin) gov.is_sandbox = isSandbox;
                await api.post(`/api/spheres/${eid}/governance`, gov);
            }
            await place.save();
            await invalidate.entity(kind, eid);
            setNote({ ok: true, text: 'Saved.' });
        } catch (err) {
            setNote({ ok: false, text: err.response?.data?.message || 'Could not save changes.' });
        } finally {
            setSaving(false);
        }
    };

    const handleImageUpload = async (file) => {
        const fd = new FormData();
        fd.append('image', file);
        await api.post(`/api/${path}/${eid}/image`, fd);
        await invalidate.entity(kind, eid);
        setImgVersion((v) => v + 1);
    };

    const tabs = [
        { key: 'governance', label: simple ? 'Settings' : 'Governance' },
        { key: 'valuegraph', label: simple ? 'What we care about' : 'Meaning Graph' },
        { key: 'members', label: PEOPLE_TAB[kind] },
        // An alliance's or project's lists to tick before taking part, and who ticked them.
        ...(kind === 'sphere' || !perms.canManage ? [] : [{ key: 'checklists', label: 'Checklists' }, { key: 'ticks', label: 'Ticks' }]),
    ];

    return (
        <>
        <div className="ep-page-banner">
            <EntityBanner kind={kind} imageUrl={entity.has_image ? `/api/${path}/${eid}/image?v=${imgVersion}` : undefined} onUpload={handleImageUpload}
                          isAi={!!entity.image_is_ai} aiSubject={{ title: entity.name, description: entity.description || '' }}>
                <span className="ep-eyebrow">{NOUN[kind]} Management</span>
                <h1 className="ep-title">{entity.name}</h1>
                <LinkedText className="ep-description" text={splitLead(entity.description).lead} />
            </EntityBanner>
        </div>
        <div className="container">
            <aside className="management-sidebar">
                <h2>{NOUN[kind]} Management</h2>
                <p><Link to={`/${kind}?id=${eid}`}>← Back to {entity.name}</Link></p>
                {kind !== 'sphere' && entity.sphere_name && (
                    <p><strong>Sphere:</strong> <Link to={`/sphere?id=${entity.sphere_id}`}>{entity.sphere_name}</Link></p>
                )}
                {kind === 'project' && entity.owner_alliance && (
                    <p><strong>Alliance:</strong> {entity.owner_alliance}</p>
                )}
            </aside>
            <main>
                <TabSelector tabs={tabs} active={activeTab} onChange={setActiveTab} />

                <section className={`management-section tab-content ${activeTab === 'governance' ? '' : 'hidden'}`}>
                    <h3>{simple ? 'Settings' : 'Governance Settings'}</h3>
                    <form onSubmit={saveGovernance}>
                        <div className="form-group">
                            <label htmlFor="ent-name">Name</label>
                            <input id="ent-name" type="text" value={name} onChange={(e) => setName(e.target.value)} required />
                        </div>
                        <div className="form-group">
                            <label htmlFor="ent-description">Description</label>
                            <textarea id="ent-description" rows={4} value={description} onChange={(e) => setDescription(e.target.value)} />
                        </div>
                        <div className="management-place">
                            <PlaceFields editor={place} label="Where it is" />
                        </div>
                        {/* Hidden isn't cleared: saving in Simple sends these back as they were. */}
                        {!simple && (<>
                        <div className="form-group">
                            <label htmlFor="join-policy">Membership join policy</label>
                            <select id="join-policy" value={joinPolicy} onChange={(e) => setJoinPolicy(e.target.value)}>
                                <option value="open">Open — anyone can join directly</option>
                                <option value="approval">Approval required — {MANAGER_WORD[kind]} must approve</option>
                            </select>
                        </div>

                        <div className="form-group">
                            <label htmlFor="decision-policy">How decisions pass</label>
                            <select id="decision-policy" value={decisionPolicy} onChange={(e) => setDecisionPolicy(e.target.value)}>
                                <option value="majority">Simple majority — more weighted yes than no</option>
                                <option value="supermajority">Two-thirds supermajority</option>
                                <option value="consensus">Consensus — no weighted no votes</option>
                            </select>
                        </div>
                        <p className="management-section-sub">
                            Members vote on proposals from the {kind} page's Governance tab (liquid democracy: anyone can
                            delegate their vote to a member they trust, and a direct vote always overrides it). A policy
                            change that passes is applied automatically.
                        </p>

                        {kind === 'alliance' && (
                            <>
                                <div className="form-group">
                                    <label htmlFor="pm-policy">Projects managed by</label>
                                    <select id="pm-policy" value={pmPolicy} onChange={(e) => setPmPolicy(e.target.value)}>
                                        <option value="single-pm">Each project's own manager</option>
                                        <option value="board">The Lead and Board members too</option>
                                    </select>
                                </div>
                                <div className="form-group">
                                    <label htmlFor="confirm-policy">Acceptances of the alliance's openings confirmed by</label>
                                    <select id="confirm-policy" value={confirmPolicy} onChange={(e) => setConfirmPolicy(e.target.value)}>
                                        <option value="lead">The Lead only</option>
                                        <option value="board">The Lead and Board members</option>
                                        <option value="any-member">Any member</option>
                                    </select>
                                </div>
                            </>
                        )}
                        </>)}

                        {kind === 'project' && (
                            <div className="form-group">
                                <label htmlFor="phase">Project phase</label>
                                <select id="phase" value={phase} onChange={(e) => setPhase(e.target.value)}>
                                    <option value="ongoing">Ongoing — taking openings and contributors</option>
                                    <option value="closed">Closed — archived; no new openings</option>
                                </select>
                            </div>
                        )}

                        {kind === 'sphere' && (
                            <>
                                <div className="form-group management-toggle">
                                    <label>
                                        <input type="checkbox" checked={isPublic} onChange={(e) => setIsPublic(e.target.checked)} />
                                        {' '}Public activity
                                    </label>
                                    <p className="management-section-sub">
                                        When on, anyone — even visitors without an account — can see this sphere's
                                        projects, alliances and openings.
                                    </p>
                                </div>
                                <div className="form-group">
                                    <label htmlFor="link-policy">Who a link opens for</label>
                                    <select id="link-policy" value={linkPolicy} disabled={entity.is_demo}
                                            onChange={(e) => setLinkPolicy(e.target.value)}>
                                        <option value="anyone">Anyone with the link</option>
                                        <option value="members">Members only</option>
                                    </select>
                                </div>
                                <p className="management-section-sub">
                                        {entity.is_demo
                                            ? 'Everything in a demo sphere opens for anyone: its members are AI personas.'
                                            : <>A link to this sphere or to one of its openings, alliances or projects — shared in a
                                                post or a message — shows anyone what it is, with its picture: never who is in it.
                                                Choose <em>Members only</em> to keep all of it for this sphere&rsquo;s members.</>}
                                </p>
                                {!simple && <div className="form-group management-toggle">
                                    <label style={{ opacity: isPlatformAdmin ? 1 : 0.55 }}>
                                        <input type="checkbox" checked={isSandbox} disabled={!isPlatformAdmin} onChange={(e) => setIsSandbox(e.target.checked)} />
                                        {' '}Sandbox sphere
                                    </label>
                                    <p className="management-section-sub">
                                        Every new member who registers is automatically enrolled into this sphere.
                                        {!isPlatformAdmin && ' Only a platform administrator can change this.'}
                                    </p>
                                </div>}
                            </>
                        )}

                        <MoreInAdvanced what="Who can join and how decisions are made are" />
                        {note && <p className={note.ok ? 'xc-edit-ok' : 'xc-edit-err'}>{note.text}</p>}
                        <button type="submit" className="btn-orange" disabled={saving}>{saving ? 'Saving…' : 'Save Changes'}</button>
                    </form>
                </section>

                <section className={`management-section tab-content ${activeTab === 'valuegraph' ? '' : 'hidden'}`}>
                    <h3>{simple ? 'What we care about' : 'Meaning Graph'}</h3>
                    <p className="management-section-sub">
                        {simple
                            ? `What this ${kind} cares about, for everyone to see.`
                            : `The values this ${kind} holds itself to — what it cares about, why, and what drift looks like.`}
                    </p>
                    <EntityValueGraph entityId={eid} canManage={perms.canManage} entityNoun={kind} />
                </section>

                <section className={`management-section tab-content ${activeTab === 'members' ? '' : 'hidden'}`}>
                    <h3>{PEOPLE_TAB[kind]}</h3>
                    <MembersList
                        kind={kind}
                        entityId={eid}
                        members={entity.members || []}
                        pending={entity.pending_members || []}
                        canSetRoles={perms.canSetRoles}
                        currentUserId={userId}
                        onChanged={() => invalidate.entity(kind, eid)}
                    />
                </section>

                {kind !== 'sphere' && activeTab === 'checklists' && (
                    <section className="management-section tab-content">
                        <h3>Checklists</h3>
                        <p className="management-section-sub">
                            What everyone ticks before they help, put on this {kind}&rsquo;s openings.
                        </p>
                        <ManageChecklists groupId={eid} />
                    </section>
                )}
                {kind !== 'sphere' && activeTab === 'ticks' && (
                    <section className="management-section tab-content">
                        <h3>Ticks</h3>
                        <GroupTicks groupId={eid} />
                    </section>
                )}
            </main>
        </div>
        </>
    );
}

EntityManagement.propTypes = { kind: PropTypes.oneOf(['sphere', 'alliance', 'project']).isRequired };
