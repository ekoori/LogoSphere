// EntityPage — /sphere, /alliance, /project. One page replaces the three,
// which were ~80% the same: banner up top, Meaning Trail + Openings + People
// in the main column, membership/links/charter in the aside. The per-kind
// differences (what the aside lists, role tiers, join prompt) are data here.
//
// Data: one detail request via the query layer (members, value cards and a
// sphere's alliance/project ids embedded). Activity (openings, trail) is only
// fetched for viewers allowed to see it. A logged-out visitor sees a sphere
// through the no-auth endpoint, and an alliance or project through the detail
// one: what a direct link shows (server: app/utils/links.py), everything in
// the demo.
import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import PropTypes from 'prop-types';
import api from '../api';
import { useLogin } from '../App';
import { useEntity, usePublicSphere, useOpenings, useInvalidate, useEntityIndex, ID_KEY } from '../utils/queries';
import { usePermissions } from '../utils/usePermissions';
import CompactValueGraph from '../components/CompactValueGraph';
import EntityBanner from '../components/EntityBanner';
import Openings from '../components/Openings';
import TrailView from '../components/TrailView';
import TabSelector from '../components/TabSelector';
import MembersList from '../components/MembersList';
import GovernancePanel from '../components/GovernancePanel';
import Avatar from '../components/Avatar';
import { mapService } from '../utils/mappers';
import { DemoTag, PersonaTag } from '../components/DemoTags';
import { OPENINGS_TAB, TRAIL_TAB, tabFrom } from '../utils/tabs';
import { useSimple } from '../utils/useSimple';
import { ExactSpot } from '../components/WhereLine';
import { messagesHref } from '../utils/thread';
import Announcements from '../components/Announcements';
import GroupDocuments from '../components/GroupDocuments';
import GroupChecklists from '../components/Checklists';
import EventList from '../components/EventList';
import { InviteLink } from '../components/Invitations';
import { OutsideNote, SignInToSee } from '../components/OutsideNote';
import { useDocumentTitle } from '../utils/useDocumentTitle';
import ShareLink from '../components/ShareLink';
import LinkedText from '../components/LinkedText';
import { splitLead } from '../utils/textLinks';
import '../styles/EntityPage.css';
import '../styles/ValueCardChip.css';

const NOUN = { sphere: 'Sphere', alliance: 'Alliance', project: 'Project' };
const TAB_KEYS = [TRAIL_TAB, OPENINGS_TAB, 'events', 'members', 'governance', 'about'];
const STATUS_META = {
    'Initiated':   { cls: 'status--initiated',   label: 'Initiated' },
    'In Progress': { cls: 'status--in-progress',  label: 'In Progress' },
    'Completed':   { cls: 'status--completed',    label: 'Completed' },
    'Paused':      { cls: 'status--paused',       label: 'Paused' },
};
// Role tiers shown in the aside, per kind: [role, label, css]
const TIERS = {
    sphere: [],
    alliance: [['admin', 'Lead', 'admin'], ['steward', 'Board members', 'steward'], ['member', 'Members', 'member']],
    project: [['manager', 'Manager', 'admin'], ['steward', 'Stewards', 'steward'], ['contributor', 'Contributors', 'steward'], ['observer', 'Observers', 'member']],
};

function RoleTier({ label, cls, people }) {
    if (!people.length) return null;
    return (
        <div className="ep-role-tier">
            <span className={`ep-role-label role--${cls}`}>{label}</span>
            <div className="ep-roster">
                {people.map((m) => (
                    <Link key={m.id} to={`/user?id=${m.id}`} className={`ep-member-pill ep-member-pill--${cls}`}>
                        <Avatar userId={m.id} name={m.name} size={22} />
                        <span className="ep-member-name">{m.name}</span>
                        {m.is_agent && <PersonaTag compact />}
                    </Link>
                ))}
            </div>
        </div>
    );
}

export default function EntityPage({ kind }) {
    const simple = useSimple();
    const [params] = useSearchParams();
    const id = params.get('id');
    const legacyName = params.get('name');
    const { userId, authChecked } = useLogin();
    const { entityHref, sphereIdByName, allianceIdByName, projectIdByName } = useEntityIndex();
    const invalidate = useInvalidate();

    // Legacy ?name= links: resolve to an id through the cached index.
    const byName = { sphere: sphereIdByName, alliance: allianceIdByName, project: projectIdByName }[kind];
    const resolvedId = id || (legacyName ? byName[legacyName] : null);

    const anonymous = authChecked && !userId;
    const viaPublic = anonymous && kind === 'sphere';
    const detail = useEntity(kind, resolvedId, { enabled: !!userId || (anonymous && kind !== 'sphere') });
    const pub = usePublicSphere(resolvedId, { enabled: viaPublic });
    const entity = viaPublic ? pub.data : detail.data;
    const loading = !authChecked || (viaPublic ? pub.isLoading : detail.isLoading) || (!id && legacyName && !resolvedId && !detail.isError);

    const perms = usePermissions(kind, entity);
    const canViewActivity = anonymous ? !!(entity?.is_public || entity?.is_demo) : perms.canViewActivity;

    const openings = useOpenings({ enabled: !!userId && canViewActivity });
    const tabParam = params.get('tab');
    const [activeTab, setActiveTab] = useState(() => tabFrom(tabParam, TAB_KEYS));
    useEffect(() => { setActiveTab(tabFrom(tabParam, TAB_KEYS)); }, [kind, id, tabParam]);
    const [showNewOpening, setShowNewOpening] = useState(false);
    const [joining, setJoining] = useState(false);
    const [joinNote, setJoinNote] = useState(null);
    const [leaveArmed, setLeaveArmed] = useState(false);
    const mainRef = useRef(null);

    const eid = entity ? (entity[ID_KEY[kind]] || entity.id) : null;
    useDocumentTitle(entity?.name);

    if (loading) return <div className="ep-loading">Loading…</div>;
    if (!entity) return (
        <div className="ep-page">
            {anonymous
                ? <SignInToSee what={kind === 'sphere' ? 'This sphere is for its members.' : `This ${kind} is for its sphere's members.`} />
                : <p className="ep-not-found">{`${NOUN[kind]} not found.`}</p>}
        </div>
    );

    // Openings shown on this page: posted in the sphere / by the entity / for its projects.
    const projectNames = new Set(kind === 'sphere' ? (entity.project_list || []).map((p) => p.name) : (entity.projects || []));
    const myOpenings = anonymous
        ? (entity.openings || []).map(mapService)
        : (openings.data || []).filter((s) =>
            (kind === 'sphere' && (s.sphere_id === eid || (s.shared_with || []).some((x) => x.id === eid)))
            || s.provider_id === eid
            || (kind !== 'sphere' && s.project_name && projectNames.has(s.project_name))
            || (kind === 'project' && s.project_name === entity.name)
        ).map(mapService);

    // The banner shows a description's first paragraph, like a tagline. The rest
    // is the About tab, or under the banner for someone who sees no tabs.
    const about = splitLead(entity.description);
    const aboutText = about.rest ? <LinkedText className="ep-about-text" text={about.rest} /> : null;
    const members = entity.members || [];
    const memberCount = entity.member_count ?? members.length;
    const isClosed = kind === 'project' && entity.phase === 'closed';
    const statusInfo = kind !== 'project' ? null
        : isClosed ? { cls: 'status--paused', label: 'Closed' }
            : (STATUS_META[entity.status] || { cls: 'status--in-progress', label: 'Ongoing' });
    const inGroup = !!userId && (perms.isMember || perms.canManage);
    // The server's rule: in an open group any member invites, else its managers.
    const canInvite = inGroup && !isClosed && (perms.canManage || (entity.join_policy || 'open') === 'open');
    const actingAs = {
        id: eid, name: entity.name,
        sphereId: kind === 'sphere' ? eid : entity.sphere_id,
        sphereName: kind === 'sphere' ? entity.name : entity.sphere_name,
        projectName: kind === 'project' ? entity.name : undefined,
    };

    const handleJoin = async () => {
        if (joining || !userId) return;
        setJoining(true);
        setJoinNote(null);
        try {
            const res = await api.post(`/api/${kind}s/${eid}/join`);
            if (res.data?.pending) setJoinNote({ ok: true, text: 'Request sent — a manager will approve it.' });
            await invalidate.entity(kind, eid);
        } catch (e) {
            setJoinNote({ ok: false, text: e.response?.data?.message || `Could not join this ${kind}.` });
        } finally {
            setJoining(false);
        }
    };

    // The founder stays (the server's rule): admin1, an alliance's Lead, a project's manager.
    const isFounder = String(entity.admin1 || '') === String(userId)
        || (kind === 'alliance' && perms.role === 'admin') || (kind === 'project' && perms.role === 'manager');
    const handleLeave = async () => {
        if (joining) return;
        if (!leaveArmed) { setLeaveArmed(true); return; }
        setJoining(true);
        setJoinNote(null);
        try {
            const res = await api.post(`/api/${kind}s/${eid}/leave`);
            setJoinNote({ ok: true, text: res.data?.message || `You've left the ${kind}.` });
            await Promise.all([invalidate.entity(kind, eid), invalidate.openings()]);
        } catch (e) {
            setJoinNote({ ok: false, text: e.response?.data?.message || `Could not leave this ${kind}.` });
        } finally {
            setJoining(false);
            setLeaveArmed(false);
        }
    };

    const refresh = () => Promise.all([invalidate.entity(kind, eid), invalidate.openings()]);
    const showAbout = () => {
        setActiveTab('about');
        const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
        requestAnimationFrame(() => mainRef.current?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' }));
    };

    return (
        <div className={`ep-page ep-page--${kind}`}>
            <EntityBanner kind={kind} imageUrl={entity.has_image ? `/api/${kind}s/${eid}/image` : undefined} isAi={!!entity.image_is_ai}>
                <div className="ep-meta-row">
                    <span className="ep-eyebrow">{NOUN[kind]}</span>
                    {entity.is_demo && <DemoTag />}
                    {statusInfo && <span className={`ep-status-badge ${statusInfo.cls}`}>{statusInfo.label}</span>}
                    {entity.location && <span className="ep-location-chip">{entity.location}</span>}
                    {entity.distance && <span className="ep-location-chip">{entity.distance.text}</span>}
                    {kind !== 'sphere' && entity.sphere_name && (
                        <Link to={entityHref('sphere', entity.sphere_name, entity.sphere_id)} className="ep-sphere-chip">{entity.sphere_name}</Link>
                    )}
                    {memberCount > 0 && (
                        <span className="ep-location-chip">{memberCount} member{memberCount !== 1 ? 's' : ''}</span>
                    )}
                    {entity.is_public && kind === 'sphere' && <span className="ep-location-chip">Public</span>}
                    {perms.canManage && (
                        <Link to={`/${kind}-management?id=${eid}`} className="ep-sphere-chip">
                            ⚙ Manage {NOUN[kind]}{perms.managesAsAdmin && ' (admin)'}
                        </Link>
                    )}
                    <ShareLink path={`/${kind}?id=${eid}`} title={entity.name} onBanner />
                </div>
                <h1 className="ep-title">{entity.name}</h1>
                {kind === 'project' && (entity.owner_alliance ? (
                    <p className="ep-lead-alliance">Led by <Link to={entityHref('alliance', entity.owner_alliance)} className="ep-alliance-link">{entity.owner_alliance}</Link></p>
                ) : entity.owner_name && (
                    <p className="ep-lead-alliance">by <Link to={entity.owner_id ? `/user?id=${entity.owner_id}` : '/user'} className="ep-alliance-link">{entity.owner_name}</Link></p>
                ))}
                <LinkedText className="ep-description" text={about.lead} />
                {about.rest && canViewActivity && (
                    <button type="button" className="ep-more-about" onClick={showAbout}>more…</button>
                )}
                {!perms.isMember && userId && !entity.outside && (
                    <button className="btn btn-accent" onClick={handleJoin} disabled={joining} style={{ marginTop: '0.6rem' }}>
                        {joining ? 'Joining…' : `+ Join this ${NOUN[kind]}`}
                    </button>
                )}
                {perms.isMember && userId && !isFounder && (
                    <button className={`ep-leave-btn ${leaveArmed ? 'is-armed' : ''}`} onClick={handleLeave} disabled={joining}
                            onBlur={() => setLeaveArmed(false)}>
                        {joining ? 'Leaving…' : leaveArmed ? `Really leave ${entity.name}?` : `Leave this ${NOUN[kind].toLowerCase()}`}
                    </button>
                )}
                {userId && entity.contact && String(entity.contact.id) !== String(userId) && (
                    <Link className="msg-link ep-msg-link" to={messagesHref(entity.contact.id, { kind, id })}>
                        Message {entity.contact.name}
                    </Link>
                )}
                {joinNote && <p className={joinNote.ok ? 'ep-empty' : 'ep-not-found'} style={{ marginTop: '0.4rem' }}>{joinNote.text}</p>}
            </EntityBanner>

            {entity.is_demo && (
                <div className="demo-strip" role="note">
                    <span aria-hidden="true">✦</span>
                    <div>
                        <strong>Demo {NOUN[kind].toLowerCase()}.</strong> Most members here are AI personas:
                        famous names playing everyday neighbours. Try anything; nothing here is real.
                    </div>
                </div>
            )}

            <ExactSpot key={eid} point={entity.point} />

            {inGroup && (
                <div className="grp-top" key={`top-${eid}`}>
                    <Announcements groupId={eid} />
                    {canInvite && <InviteLink groupId={eid} />}
                </div>
            )}

            {!canViewActivity ? (
                (anonymous || entity.outside) ? (
                    // Opened by a link from outside: what it is, and how to take part.
                    <div className="ep-outside">
                        {aboutText}
                        <OutsideNote noun={kind} signedIn={!!userId} isDemo={!!entity.is_demo}
                                     sphere={kind !== 'sphere' && entity.sphere_id ? { id: entity.sphere_id, name: entity.sphere_name } : null} />
                        {(entity.value_cards || []).length > 0 && (
                            <div className="ep-aside-section">
                                <h4>{simple ? 'What we care about' : 'Charter'}</h4>
                                <CompactValueGraph entityId={eid} cards={entity.value_cards} currentUserId={userId} manageHref={null} />
                            </div>
                        )}
                    </div>
                ) : (
                    <div className="ep-outside">
                        {aboutText}
                        <p className="ep-empty" style={{ padding: '0 0.5rem' }}>
                            {`Join this ${kind} to see its meaning trail, openings and people.`}
                        </p>
                    </div>
                )
            ) : (
                <div className="ep-layout">
                    <aside className="ep-aside">
                        {TIERS[kind].length > 0 && (
                            <div className="ep-aside-section">
                                <h4>{kind !== 'alliance' ? 'Contributors' : simple ? 'Who runs it' : 'Governance'}</h4>
                                {TIERS[kind].map(([role, label, cls]) => (
                                    <RoleTier key={role} label={label} cls={cls} people={members.filter((m) => m.role === role)} />
                                ))}
                                {members.length === 0 && <p className="ep-empty">No members yet.</p>}
                            </div>
                        )}

                        {kind === 'sphere' && (entity.alliance_list || []).length > 0 && (
                            <div className="ep-aside-section">
                                <h4>Alliances</h4>
                                <ul className="ep-project-list">
                                    {entity.alliance_list.map((a) => (
                                        <li key={a.id}><Link to={`/alliance?id=${a.id}`} className="ep-project-link">{a.name}<span className="ep-project-arrow">→</span></Link></li>
                                    ))}
                                </ul>
                            </div>
                        )}
                        {kind === 'sphere' && (entity.project_list || []).length > 0 && (
                            <div className="ep-aside-section">
                                <h4>Projects</h4>
                                <ul className="ep-project-list">
                                    {entity.project_list.map((p) => (
                                        <li key={p.id}><Link to={`/project?id=${p.id}`} className="ep-project-link">{p.name}<span className="ep-project-arrow">→</span></Link></li>
                                    ))}
                                </ul>
                            </div>
                        )}
                        {kind === 'alliance' && (entity.projects || []).length > 0 && (
                            <div className="ep-aside-section">
                                <h4>Projects</h4>
                                <ul className="ep-project-list">
                                    {entity.projects.map((p, i) => (
                                        <li key={i}><Link to={entityHref('project', p)} className="ep-project-link">{p}<span className="ep-project-arrow">→</span></Link></li>
                                    ))}
                                </ul>
                            </div>
                        )}

                        {kind !== 'sphere' && !anonymous && <GroupDocuments groupId={eid} />}
                        {kind !== 'sphere' && !anonymous && (
                            <GroupChecklists groupId={eid} manageHref={`/${kind}-management?id=${eid}&tab=checklists`} />
                        )}

                        <div className="ep-aside-section">
                            <h4>{simple ? 'What we care about' : 'Charter'}</h4>
                            {userId && (
                                <Link className="ep-project-link" to={`/meaning-graph?owner=${eid}`}>See it in the Meaning Graph<span className="ep-project-arrow">→</span></Link>
                            )}
                            <CompactValueGraph
                                entityId={eid}
                                cards={entity.value_cards}
                                currentUserId={userId}
                                manageHref={perms.canManage ? `/${kind}-management?id=${eid}` : null}
                            />
                        </div>
                    </aside>

                    <main className="ep-main" ref={mainRef}>
                        <TabSelector
                            tabs={[
                                { key: 'meaning_trail', label: 'Meaning Trail' },
                                { key: 'offers-needs', label: 'Offers & Needs' },
                                ...(inGroup ? [{ key: 'events', label: 'Events' }] : []),
                                // Visitors get the count on the banner, not the people.
                                ...(userId ? [{ key: 'members', label: `People (${members.length})` }] : []),
                                // Simple has no Governance tab, but a link to a vote still opens it.
                                ...(userId && (!simple || activeTab === 'governance') ? [{ key: 'governance', label: 'Governance' }] : []),
                                ...(about.rest ? [{ key: 'about', label: 'About' }] : []),
                            ]}
                            active={activeTab}
                            onChange={setActiveTab}
                        />

                        {activeTab === 'events' && inGroup && (
                            <>
                                {!isClosed && (
                                    <div className="ep-manage-form-toggle">
                                        <Link className="btn btn-accent" to={`/event-edit?group=${eid}&kind=${kind}`}>+ Put on an event</Link>
                                    </div>
                                )}
                                <EventList groupId={eid} empty={`Nothing is on in this ${kind} yet.`} />
                            </>
                        )}

                        {activeTab === 'about' && (
                            <section className="ep-about" aria-label={`About this ${kind}`}>
                                {aboutText || <p className="empty-state">{`Nothing more about this ${kind} yet.`}</p>}
                            </section>
                        )}

                        {activeTab === 'governance' && (
                            <GovernancePanel kind={kind} entityId={eid} canManage={perms.canManage} />
                        )}

                        {activeTab === 'members' && (
                            <MembersList
                                kind={kind}
                                entityId={eid}
                                members={members}
                                pending={entity.pending_members || []}
                                canSetRoles={perms.canSetRoles}
                                currentUserId={userId}
                                onChanged={refresh}
                            />
                        )}

                        {activeTab === 'meaning_trail' && (
                            // A visitor of a public sphere can't load its trail (it's
                            // members-only); don't tell them it's empty.
                            anonymous && !entity.is_demo
                                ? <p className="empty-state"><Link to="/login">Log in</Link> to see this {kind}'s Meaning Trail.</p>
                                : <TrailView key={eid} trailId={eid} empty={`No meaning trail recorded yet for this ${kind}.`} />
                        )}

                        {activeTab === 'offers-needs' && (
                            <>
                                {isClosed && (
                                    <p className="ep-empty">This project is closed — it takes no new openings.</p>
                                )}
                                {perms.canManage && !simple && !isClosed && (
                                    <div className="ep-manage-form-toggle">
                                        <button className="btn btn-accent" onClick={() => setShowNewOpening((v) => !v)}>
                                            {showNewOpening ? 'Cancel' : `+ Post an Opening as ${entity.name}`}
                                        </button>
                                    </div>
                                )}
                                {myOpenings.length === 0 && !showNewOpening ? (
                                    <p className="empty-state">No offers or needs posted for this {kind} yet.</p>
                                ) : (
                                    <Openings
                                        services={myOpenings}
                                        newServiceVisible={showNewOpening && !simple}
                                        onServiceAdded={refresh}
                                        currentUserId={userId}
                                        actingAs={perms.canManage && !simple ? actingAs : null}
                                    />
                                )}
                            </>
                        )}
                    </main>
                </div>
            )}
        </div>
    );
}

EntityPage.propTypes = { kind: PropTypes.oneOf(['sphere', 'alliance', 'project']).isRequired };
