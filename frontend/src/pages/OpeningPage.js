// OpeningPage — detail view for a single opening (offer or need).
// Mirrors ExchangePage's hero/sidebar structure so the two detail pages feel
// like the same family: title, sphere | project context, full status
// progression (with per-phase dates), description, and the accept/confirm/
// reject/like actions that used to only live on the card.
import React, { useState, useEffect, useCallback } from 'react';
import { useSearchParams, Link, useNavigate } from 'react-router-dom';
import { useLogin } from '../App';
import api from '../api';
import StatusProgression from '../components/StatusProgression';
import LikeTimestamp from '../components/LikeTimestamp';
import EntityBanner from '../components/EntityBanner';
import Avatar from '../components/Avatar';
import { mapService } from '../utils/mappers';
import { buildOpeningProgress } from '../utils/openingProgress';
import { useManagedEntities } from '../utils/useManagedEntities';
import { useSimple } from '../utils/useSimple';
import { DemoTag, PersonaTag } from '../components/DemoTags';
import PlaceFields from '../components/PlaceFields';
import { ExactSpot, WhereLine } from '../components/WhereLine';
import { usePlace } from '../utils/usePlace';
import MessageRespondents from '../components/MessageRespondents';
import { ReportButton } from '../components/Safety';
import { messagesHref } from '../utils/thread';
import { ShareOpening } from '../components/Sharing';
import { OutsideNote, SignInToSee } from '../components/OutsideNote';
import { useDocumentTitle } from '../utils/useDocumentTitle';
import { inSphere } from '../utils/sharing';
import ShareLink from '../components/ShareLink';
import { kindBadge } from '../utils/kinds';
import { KindPicker, TimeCommitment, TimeLine } from '../components/KindFields';
import { RequirementsField, RequirementsList, TickList, TicksShown } from '../components/Requirements';
import { allToTick, linkedDocuments, parseLines, requirementsProblem, sameItems, ticksToSend } from '../utils/requirements';
import { AttachedDocuments, DocumentPicker } from '../components/GroupDocuments';
import { ChecklistPicker, ChecklistShown } from '../components/Checklists';
import { EventPicker, LinkedEvent } from '../components/LinkedEvent';
import LinkedText from '../components/LinkedText';
import '../styles/Exchange.css';
import '../styles/Openings.css';
import '../styles/EntityPage.css';
import '../styles/Sharing.css';

const TYPE_LABEL = { offer: 'Offer', need: 'Need' };
const TYPE_PILL  = { offer: 'pill-clay', need: 'pill-honey' };

function OpeningPage() {
    const [searchParams] = useSearchParams();
    const openingId = searchParams.get('id');
    const { userId, authChecked } = useLogin();
    const simple = useSimple();
    const navigate = useNavigate();

    const [service, setService] = useState(null);
    const [loading, setLoading] = useState(true);
    const [fetchError, setFetchError] = useState(null);
    const [liked, setLiked] = useState(false);
    const [likes, setLikes] = useState(0);
    const [likedBy, setLikedBy] = useState([]);
    const [busy, setBusy] = useState(false);
    const [actionError, setActionError] = useState('');
    const [acceptAs, setAcceptAs] = useState('');
    const [imgVersion, setImgVersion] = useState(0);
    const [editing, setEditing] = useState(false);
    const [editTitle, setEditTitle] = useState('');
    const [editDesc, setEditDesc] = useState('');
    const [editKind, setEditKind] = useState('');
    const [editTime, setEditTime] = useState('');
    const [editReqs, setEditReqs] = useState('');
    const [editDocs, setEditDocs] = useState([]);
    const [editChecklist, setEditChecklist] = useState(null);
    const [editEvent, setEditEvent] = useState(null);
    const [ticked, setTicked] = useState([]);           // before accepting, or ticking what was added since
    const [savingEdit, setSavingEdit] = useState(false);
    const [editNote, setEditNote] = useState(null);
    // Two-step cancel: first click asks, second confirms (no modal dialogs).
    const [confirmCancel, setConfirmCancel] = useState(false);
    const managed = useManagedEntities(userId);
    const place = usePlace('openings', editing ? openingId : null);

    const fetchService = useCallback(async () => {
        if (!openingId) { setFetchError('No opening ID provided.'); setLoading(false); return; }
        try {
            const res = await api.get(`/api/openings/${openingId}`);
            const mapped = mapService(res.data);
            setService(mapped);
            setLiked(mapped.likedByCurrentUser);
            setLikes(mapped.likesCount);
            setLikedBy(mapped.likedBy || []);
        } catch (e) {
            setFetchError(
                e.response?.status === 401 ? 'signin'
                : e.response?.status === 404 ? 'Opening not found.'
                    : e.response?.status === 403 ? 'Join this sphere to view this opening.'
                        : 'Could not load opening. Please try again.'
            );
        } finally {
            setLoading(false);
        }
    }, [openingId]);

    // Again once the session check answers: someone signed in sees more than a visitor.
    useEffect(() => { fetchService(); }, [fetchService, userId]);
    useDocumentTitle(service?.title);

    const handleLike = async () => {
        const prevLiked = liked, prevLikes = likes;
        const want = !liked;
        setLiked(want);
        setLikes((n) => (want ? n + 1 : n - 1));
        try {
            // Explicit target state - a retried request is a no-op, not a flip.
            const res = await api.post(`/api/openings/${openingId}/like`, { liked: want });
            setLiked(res.data.liked);
            setLikes(res.data.likes);
            setLikedBy(res.data.liked_by || []);
        } catch (e) {
            setLiked(prevLiked);
            setLikes(prevLikes);
        }
    };

    const handleAccept = async () => {
        if (busy) return;
        setBusy(true);
        setActionError('');
        try {
            await api.post(`/api/openings/${openingId}/accept`, {
                ...(!simple && acceptAs ? { acting_as_id: acceptAs } : {}),
                ticks: ticked.filter((t) => allToTick(service.requirements, service.checklist).includes(t)),
            });
            setTicked([]);
            await fetchService();
        } catch (e) {
            setActionError(e.response?.data?.message || 'Could not accept this opening.');
        } finally {
            setBusy(false);
        }
    };

    // The opening asked for more after you accepted: tick that too, so it can be confirmed.
    const handleTickMore = async (missing) => {
        if (busy) return;
        setBusy(true);
        setActionError('');
        try {
            await api.post(`/api/openings/${openingId}/accept`, {
                ticks: ticksToSend(allToTick(service.requirements, service.checklist), missing, ticked),
            });
            setTicked([]);
            await fetchService();
        } catch (e) {
            setActionError(e.response?.data?.message || 'Could not send your ticks.');
        } finally {
            setBusy(false);
        }
    };

    const handleConfirm = async (accepterId) => {
        if (busy) return;
        setBusy(true);
        setActionError('');
        try {
            const res = await api.post(`/api/openings/${openingId}/confirm`, { accepter_id: accepterId });
            if (res.data?.exchange_id) navigate(`/exchange?id=${res.data.exchange_id}`);
            else await fetchService();
        } catch (e) {
            setActionError(e.response?.data?.message || 'Could not confirm this acceptance.');
        } finally {
            setBusy(false);
        }
    };

    const startEditing = () => {
        setEditTitle(service.title || '');
        setEditDesc(service.description || '');
        setEditKind(service.kind || '');
        setEditTime(service.timeCommitment || '');
        setEditReqs(service.requirements.join('\n'));
        // Those still there: a removed one drops out once the documents are changed.
        setEditDocs(service.documents.map((d) => d.id));
        setEditChecklist(service.checklist?.id || null);
        setEditEvent(service.eventId || null);
        setEditNote(null);
        setEditing(true);
    };

    const handleEditSubmit = async (e) => {
        e.preventDefault();
        if (savingEdit) return;
        const title = editTitle.trim();
        if (!title) { setEditNote({ ok: false, text: 'Title cannot be empty.' }); return; }
        if (place.problem) { setEditNote({ ok: false, text: place.problem }); return; }
        const reqs = parseLines(editReqs);
        const reqsWrong = requirementsProblem(reqs);
        if (reqsWrong) { setEditNote({ ok: false, text: reqsWrong }); return; }
        const reqsChanged = !sameItems(reqs, service.requirements);
        const docsChanged = !sameItems(editDocs, service.documents.map((d) => d.id));
        const checklistChanged = (editChecklist || null) !== (service.checklist?.id || null);
        const eventAfter = editKind === 'help' ? editEvent : null;
        const eventChanged = (eventAfter || null) !== (service.eventId || null);
        setSavingEdit(true);
        // Either change may branch a new version (the old one is frozen because
        // an exchange links to it): follow to whichever is current now.
        let currentId = openingId;
        try {
            const time = editKind === 'help' ? editTime.trim() : '';
            const kindChanged = (editKind || null) !== (service.kind || null)
                || (time || null) !== (service.timeCommitment || null);
            if (title !== service.title || editDesc !== service.description || kindChanged || reqsChanged || docsChanged || checklistChanged || eventChanged) {
                const res = await api.patch(`/api/openings/${openingId}`, {
                    title, description: editDesc,
                    ...(kindChanged ? { kind: editKind || null, time_commitment: time || null } : {}),
                    ...(reqsChanged ? { requirements: reqs } : {}),
                    ...(docsChanged ? { document_ids: editDocs } : {}),
                    ...(checklistChanged ? { checklist_id: editChecklist } : {}),
                    ...(eventChanged && editKind === 'help' ? { event_id: eventAfter } : {}),
                });
                if (res.data?.versioned && res.data.service?.service_id) currentId = res.data.service.service_id;
            }
            const placed = await place.save(currentId);
            if (placed?.id) currentId = placed.id;
            setEditing(false);
            setEditNote({ ok: true, text: 'Opening updated.' });
            if (currentId !== openingId) navigate(`/opening?id=${currentId}`);
            else await fetchService();
        } catch (err) {
            setEditNote({ ok: false, text: err.response?.data?.message || 'Could not save changes.' });
            if (currentId !== openingId) {      // half of it did save, as a new version
                setEditing(false);
                navigate(`/opening?id=${currentId}`);
            }
        } finally {
            setSavingEdit(false);
        }
    };

    const handleReject = async (accepterId) => {
        if (busy) return;
        setBusy(true);
        setActionError('');
        try {
            await api.post(`/api/openings/${openingId}/reject`, { accepter_id: accepterId });
            await fetchService();
        } catch (e) {
            setActionError(e.response?.data?.message || 'Could not decline this acceptance.');
        } finally {
            setBusy(false);
        }
    };

    // Withdraw the opening: it leaves the marketplace and pending accepters are told.
    const handleCancel = async () => {
        if (busy) return;
        if (!confirmCancel) { setConfirmCancel(true); return; }
        setConfirmCancel(false);
        setBusy(true);
        setActionError('');
        try {
            await api.post(`/api/openings/${openingId}/cancel`, {});
            await fetchService();
        } catch (e) {
            setActionError(e.response?.data?.message || 'Could not cancel this opening.');
        } finally {
            setBusy(false);
        }
    };

    if (loading || !authChecked) return <div className="xc-loading">Loading opening…</div>;
    if (fetchError === 'signin') return <SignInToSee what="This opening is for its sphere's members." />;
    if (fetchError || !service) return <div className="xc-error-state">{fetchError || 'Opening not found.'}</div>;

    const isPerpetual = service.cadence === 'perpetual';
    // "Mine": the API says so (provider, the human who posted for an entity, or
    // a manager of the providing entity), or the provider id is simply me. A
    // platform admin may MANAGE any opening without it being their own.
    const isOwnOpening = service.isProvider || !!(userId && service.providerId && userId === service.providerId);
    const canManage = service.canManage || isOwnOpening;
    const isCancelled = service.status === 'Cancelled';
    const lockedToOther = service.status === 'Accepted' && !isPerpetual && !service.myAcceptance;
    const outside = service.outside;
    const canAccept = userId && !outside && !isOwnOpening && !service.myAcceptance && !lockedToOther
        && !isCancelled && service.status !== 'Completed';
    // What it asks that you haven't ticked yet, once you accepted (it may have asked for more since).
    const toTick = allToTick(service.requirements, service.checklist);
    const myMissing = (service.myAcceptance && service.acceptanceTicks[service.myAcceptance.accepter_id]?.missing) || [];
    // Cancellable until an exchange has started from it (a perpetual opening
    // can always be closed to new acceptances).
    const canCancel = canManage && service.isCurrent && !isCancelled && service.status !== 'Completed'
        && !(service.status === 'In Progress' && !isPerpetual);
    // Alliances/projects the viewer manages that may accept this opening: only
    // those within the opening's sphere (or any, if the opening is standalone).
    const acceptAsOptions = managed.filter(
        (m) => m.kind !== 'sphere' && (!service.sphereId || inSphere(service, m.sphere_id))
    );

    const { steps, currentIndex: stepIdx } = buildOpeningProgress({
        status: service.status,
        cadence: service.cadence,
        postedAt: service.postedAt,
        acceptedAt: service.acceptedAt,
        inProgressAt: service.inProgressAt,
        completedAt: service.completedAt,
        activity: service.activity,
    });

    const pillClass = TYPE_PILL[service.type] || 'pill-clay';
    const typeLabel = TYPE_LABEL[service.type] || service.type;
    const sphere = service.spheres?.[0];

    const handleImageUpload = async (file) => {
        const fd = new FormData();
        fd.append('image', file);
        await api.post(`/api/openings/${openingId}/image`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
        await fetchService();
        setImgVersion((v) => v + 1);
    };

    return (
        <div className="xc-page xc-page--banner">
            {/* ── Banner ───────────────────────────────────────────────── */}
            <EntityBanner kind="opening" imageUrl={service.hasImage ? `/api/openings/${openingId}/image?v=${imgVersion}` : undefined} onUpload={canManage && !isCancelled ? handleImageUpload : undefined} asAdmin={!isOwnOpening}
                          isAi={service.imageIsAi} aiSubject={isOwnOpening ? { title: service.title, description: service.description } : null}>
                <div className="xc-page-breadcrumb">
                    <Link to="/openings">Openings</Link>
                    <span>›</span>
                    <span>{service.title}</span>
                </div>

                <div className="xc-page-header">
                    <span className={`pill ${pillClass} type-pill`}>{typeLabel}</span>
                    {kindBadge(service.kind, service.type) && <span className="loan-badge">{kindBadge(service.kind, service.type)}</span>}
                    {isPerpetual && (
                        <span className="cadence-badge cadence-badge--perpetual" title="Ongoing — can be accepted repeatedly">
                            ↻ Ongoing
                        </span>
                    )}
                    <h1 className="xc-page-title">{service.title}</h1>
                    {isCancelled && <span className="pill pill-clay">Withdrawn</span>}
                    {!isCancelled && <ShareLink path={`/opening?id=${openingId}`} title={service.title} onBanner />}
                </div>

                <div className="xc-page-meta">
                    {sphere && (
                        <Link to={sphere.id ? `/sphere?id=${sphere.id}` : '#'}>{sphere.name}</Link>
                    )}
                    {service.isDemo && <DemoTag />}
                    {service.project && (
                        <>
                            <span>|</span>
                            <Link to={service.projectId ? `/project?id=${service.projectId}` : `/project?name=${encodeURIComponent(service.project)}`}>
                                {service.project}
                            </Link>
                        </>
                    )}
                    {(service.location || service.distance) && (
                        <>
                            <span>·</span>
                            <WhereLine location={service.location} distance={service.distance} />
                        </>
                    )}
                    {service.postedAt && (
                        <>
                            <span>·</span>
                            <span>Posted {service.postedAt}</span>
                        </>
                    )}
                </div>
            </EntityBanner>

            {/* ── Status timeline ───────────────────────────────────────── */}
            <div className="xc-page-timeline">
                {isCancelled && (
                    <div className="xc-cancelled-banner">
                        This opening was withdrawn{service.type === 'need' ? ' by the requester' : ' by the provider'}. It no longer appears in the marketplace.
                    </div>
                )}
                <StatusProgression steps={steps} currentIndex={stepIdx} cancelled={isCancelled} />
            </div>

            {/* ── Body ─────────────────────────────────────────────────── */}
            <div className="xc-page-body">
                <div className="xc-page-main">
                    <div className="xc-page-section">
                        <div className="xc-section-head-row">
                            <p className="xc-page-section-heading">About this opening</p>
                            {canManage && service.isCurrent && !isCancelled && !editing && (
                                <button className="xc-inline-edit-btn" onClick={startEditing}>✎ Edit{!isOwnOpening && ' (admin)'}</button>
                            )}
                        </div>
                        {!service.isCurrent && (
                            <p className="xc-version-note">
                                This is version {service.version} — a past version kept because an exchange was created from it.
                            </p>
                        )}
                        {editing ? (
                            <form className="xc-edit-form" onSubmit={handleEditSubmit}>
                                <label className="xc-edit-label">Title</label>
                                <input
                                    className="xc-edit-input"
                                    value={editTitle}
                                    onChange={(e) => setEditTitle(e.target.value)}
                                    autoFocus
                                />
                                <label className="xc-edit-label">Description</label>
                                <textarea
                                    className="xc-edit-textarea"
                                    rows={5}
                                    value={editDesc}
                                    onChange={(e) => setEditDesc(e.target.value)}
                                />
                                <PlaceFields editor={place} label="Where" />
                                <KindPicker type={service.type} value={editKind} onChange={setEditKind} name="edit-kind" />
                                {editKind === 'help' && <TimeCommitment id="edit-time" value={editTime} onChange={setEditTime} />}
                                {editKind === 'help' && (
                                    <EventPicker id="edit-event" value={editEvent} onChange={setEditEvent} current={service.event} />
                                )}
                                <RequirementsField id="edit-reqs" value={editReqs} onChange={setEditReqs} />
                                <DocumentPicker choices={service.attachableDocuments} value={editDocs} onChange={setEditDocs} />
                                <ChecklistPicker id="edit-checklist" choices={service.attachableChecklists}
                                                 value={editChecklist} onChange={setEditChecklist} />
                                <p className="xc-edit-hint">
                                    If an exchange has already started from this opening, saving keeps the
                                    current version and creates a new one, so those exchanges stay unchanged.
                                </p>
                                <div className="xc-edit-actions">
                                    <button type="submit" className="xc-action-btn xc-action-advance" disabled={savingEdit}>
                                        {savingEdit ? 'Saving…' : 'Save changes'}
                                    </button>
                                    <button type="button" className="xc-action-btn" onClick={() => setEditing(false)} disabled={savingEdit}>
                                        Cancel
                                    </button>
                                </div>
                            </form>
                        ) : (
                            <>
                                <TimeLine text={service.timeCommitment} />
                                <LinkedEvent event={service.event} />
                                <LinkedText className="xc-about-text" text={service.description} />
                                {!canAccept && <RequirementsList items={service.requirements} />}
                                {!canAccept && <ChecklistShown checklist={service.checklist} />}
                                <AttachedDocuments documents={service.documents} />
                                <ExactSpot key={openingId} point={service.point} />
                            </>
                        )}
                        {editNote && (
                            <p className={editNote.ok ? 'xc-edit-ok' : 'xc-edit-err'}>{editNote.text}</p>
                        )}
                    </div>

                    {/* Provider view: pending acceptances awaiting confirmation. */}
                    {canManage && !isCancelled && service.pendingAcceptances?.length > 0 && (
                        <div className="xc-page-section">
                            <p className="xc-page-section-heading">Awaiting your confirmation</p>
                            <div className="service-pending" style={{ marginTop: 0 }}>
                                {service.pendingAcceptances.map((p) => {
                                    const ticks = service.acceptanceTicks[p.accepter_id];
                                    const unticked = ticks?.missing || [];
                                    return (
                                    <div key={p.accepter_id} className={`service-pending-row${ticks ? ' vol-has-ticks' : ''}`}>
                                        <span className="service-pending-name">
                                            👤{' '}
                                            {p.acting_user_id ? (
                                                <>
                                                    {p.accepter_name}
                                                    <span className="service-pending-via">
                                                        {' · via '}
                                                        <Link to={`/user?id=${p.acting_user_id}`}>{p.acting_user_name}</Link>
                                                    </span>
                                                </>
                                            ) : (
                                                <Link to={`/user?id=${p.accepter_id}`}>{p.accepter_name}</Link>
                                            )}
                                            {isOwnOpening && !p.is_agent && (
                                                <>
                                                    {' · '}
                                                    <Link to={messagesHref(p.acting_user_id || p.accepter_id, openingId)}>Message</Link>
                                                </>
                                            )}
                                        </span>
                                        <span className="service-pending-actions">
                                            <button className="service-confirm-btn" disabled={busy || unticked.length > 0}
                                                    title={unticked.length ? 'Waiting for them to tick everything it asks' : undefined}
                                                    onClick={() => handleConfirm(p.accepter_id)}>✓ Confirm</button>
                                            <button className="service-reject-btn" disabled={busy} onClick={() => handleReject(p.accepter_id)}>Decline</button>
                                        </span>
                                        {ticks && <TicksShown ticks={ticks.ticks} missing={unticked} who={p.acting_user_name || p.accepter_name} />}
                                    </div>
                                    );
                                })}
                            </div>
                        </div>
                    )}
                </div>

                {/* ── Sidebar ───────────────────────────────────────────── */}
                <div className="xc-page-sidebar">
                    <div className="xc-sidebar-card">
                        <p className="xc-sidebar-heading">Actions</p>
                        {actionError && <p className="xc-edit-err">{actionError}</p>}
                        {outside && (
                            <OutsideNote noun={service.type === 'need' ? 'need' : 'offer'} signedIn={!!userId}
                                         sphere={sphere} isDemo={service.isDemo} compact />
                        )}
                        <LikeTimestamp likedByCurrentUser={liked} likesCount={likes} likedBy={likedBy} time="" onLike={handleLike} canLike={!isOwnOpening && !outside} />
                        {canAccept && !simple && acceptAsOptions.length > 0 && (
                            <label className="service-accept-as" style={{ marginTop: '0.8em' }}>
                                <span className="service-accept-as-label">Accept as</span>
                                <select value={acceptAs} onChange={(e) => setAcceptAs(e.target.value)} disabled={busy}>
                                    <option value="">Myself</option>
                                    {acceptAsOptions.map((m) => (
                                        <option key={m.id} value={m.id}>{m.name} ({m.kind})</option>
                                    ))}
                                </select>
                            </label>
                        )}
                        {canAccept && toTick.length > 0 && (
                            <TickList items={toTick} ticked={ticked} onChange={setTicked} disabled={busy}
                                      documents={linkedDocuments(service.checklist)} />
                        )}
                        {canAccept && (
                            <button className="xc-action-btn xc-action-advance" style={{ marginTop: '0.8em' }}
                                    disabled={busy || toTick.some((r) => !ticked.includes(r))} onClick={handleAccept}>
                                {service.type === 'offer' ? '✓ Accept this Offer' : '✓ Fulfil this Need'}
                            </button>
                        )}
                        {!isOwnOpening && service.myAcceptance?.status === 'pending' && (
                            <>
                                <p style={{ fontSize: '0.85rem', color: 'var(--ink-faint)', marginTop: '0.8em' }}>
                                    ⏳ Awaiting confirmation from {service.provider}
                                </p>
                                {myMissing.length > 0 && (
                                    <>
                                        <TickList items={myMissing} ticked={ticked} onChange={setTicked} disabled={busy}
                                                  documents={linkedDocuments(service.checklist)}
                                                  lead="It asks for more since you accepted. Tick these so it can be confirmed" />
                                        <button type="button" className="xc-action-btn xc-action-advance" style={{ marginTop: '0.5em' }}
                                                disabled={busy || myMissing.some((m) => !ticked.includes(m))}
                                                onClick={() => handleTickMore(myMissing)}>
                                            Send my ticks
                                        </button>
                                    </>
                                )}
                                {/* Changed your mind? Until the provider confirms, it's yours to take back. */}
                                <button
                                    type="button"
                                    className="xc-action-btn xc-action-secondary"
                                    style={{ marginTop: '0.5em' }}
                                    disabled={busy}
                                    onClick={() => handleReject(service.myAcceptance.accepter_id)}
                                >
                                    Take back my acceptance
                                </button>
                            </>
                        )}
                        {!isOwnOpening && service.myAcceptance?.status === 'confirmed' && service.myAcceptance.exchange_id && (
                            <button
                                className="xc-action-btn xc-action-advance"
                                style={{ marginTop: '0.8em' }}
                                onClick={() => navigate(`/exchange?id=${service.myAcceptance.exchange_id}`)}
                            >
                                → View your exchange
                            </button>
                        )}
                        {userId && service.contactId && service.contactId !== userId && (
                            <Link className="msg-link" to={messagesHref(service.contactId, openingId)}>
                                {service.type === 'need' ? 'Message who needs it' : 'Message who offers it'}
                            </Link>
                        )}
                        {isOwnOpening && (service.pendingAcceptances.length + service.exchanges.length > 0) && (
                            <MessageRespondents openingId={openingId} />
                        )}
                        {userId && !isOwnOpening && (
                            <div><ReportButton report={{ kind: 'opening', id: openingId }} label="Report this opening" /></div>
                        )}
                        {isCancelled && (
                            <p style={{ fontSize: '0.85rem', color: 'var(--ink-faint)', marginTop: '0.8em' }}>
                                This opening was withdrawn and can no longer be accepted.
                            </p>
                        )}
                        {canCancel && (
                            <div className="xc-cancel-row">
                                {confirmCancel && (
                                    <button type="button" className="xc-action-btn" disabled={busy} onClick={() => setConfirmCancel(false)}>
                                        Keep it
                                    </button>
                                )}
                                <button type="button" className="xc-action-btn xc-action-secondary" disabled={busy} onClick={handleCancel}>
                                    {confirmCancel ? 'Yes, withdraw this opening' : (service.type === 'need' ? 'Withdraw this need' : 'Withdraw this offer')}
                                    {/* Someone else's opening: only the admin override allows this, and it
                                        withdraws it for everyone - not just your own acceptance. */}
                                    {!isOwnOpening && !confirmCancel && ' (platform admin)'}
                                </button>
                                {confirmCancel && (
                                    <p className="xc-cancel-hint">
                                        {service.pendingAcceptances?.length > 0
                                            ? `${service.pendingAcceptances.length} pending acceptance${service.pendingAcceptances.length > 1 ? 's' : ''} will be declined and those people notified.`
                                            : 'It leaves the marketplace; the page stays reachable by link.'}
                                    </p>
                                )}
                            </div>
                        )}
                    </div>

                    <ShareOpening
                        key={openingId}
                        opening={service}
                        userId={userId}
                        isOwn={isOwnOpening}
                        canEdit={canManage && service.isCurrent && !isCancelled}
                        onSaved={fetchService}
                    />

                    {!(outside && !service.providerId) && <div className="xc-sidebar-card">
                        <p className="xc-sidebar-heading">{service.type === 'need' ? 'Requested by' : 'Provided by'}</p>
                        <div className="xc-participants-list">
                            <div className="xc-participant">
                                <Avatar userId={service.actingUserId || service.providerId} name={service.actingUser || service.provider} size={32} />
                                {service.actingUser ? (
                                    <span>
                                        <Link to={service.actingUserId ? `/user?id=${service.actingUserId}` : '/user'}>{service.actingUser}</Link>
                                        {service.providerIsAgent && <PersonaTag />}
                                        <span className="on-behalf-of"> on behalf of </span>
                                        <strong>{service.provider}</strong>
                                    </span>
                                ) : (
                                    <span>
                                        <Link to={service.providerId ? `/user?id=${service.providerId}` : '/user'}>{service.provider}</Link>
                                        {service.providerIsAgent && <PersonaTag />}
                                    </span>
                                )}
                            </div>
                        </div>
                    </div>}

                    <div className="xc-sidebar-card">
                        <p className="xc-sidebar-heading">Details</p>
                        <div className="xc-detail-rows">
                            <div className="xc-detail-row">
                                <span className="xc-detail-label">Status</span>
                                <span className="xc-detail-value xc-status-value">{service.status}</span>
                            </div>
                            <div className="xc-detail-row">
                                <span className="xc-detail-label">Cadence</span>
                                <span className="xc-detail-value">{isPerpetual ? 'Ongoing' : 'One-time'}</span>
                            </div>
                            {sphere && (
                                <div className="xc-detail-row">
                                    <span className="xc-detail-label">Sphere</span>
                                    <span className="xc-detail-value"><Link to={`/sphere?id=${sphere.id}`}>{sphere.name}</Link></span>
                                </div>
                            )}
                        </div>
                    </div>

                    {service.exchanges && service.exchanges.length > 0 && (
                        <div className="xc-sidebar-card">
                            <p className="xc-sidebar-heading">
                                Exchanges from this opening ({service.exchanges.length})
                            </p>
                            <div className="xc-participants-list">
                                {service.exchanges.map((x) => (
                                    <div key={x.exchangeId} className="xc-participant xc-opening-exchange">
                                        <Avatar userId={x.accepterId} name={x.accepterName} size={22} />
                                        <Link to={`/exchange?id=${x.exchangeId}`}>{x.accepterName || 'A member'}</Link>
                                        {x.createdAt && <span className="xc-exchange-date">{x.createdAt}</span>}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}

                    {/* Previous versions — only those a version-branching edit kept
                        because an exchange was created from them. */}
                    {!simple && service.history && service.history.length > 0 && (
                        <div className="xc-sidebar-card">
                            <p className="xc-sidebar-heading">
                                Previous versions ({service.history.length})
                            </p>
                            <div className="xc-version-list">
                                {service.history.map((h) => (
                                    <div key={h.serviceId} className="xc-version-item">
                                        <div className="xc-version-head">
                                            <Link to={`/opening?id=${h.serviceId}`} className="xc-version-title">
                                                v{h.version}: {h.title}
                                            </Link>
                                            {h.createdAt && <span className="xc-exchange-date">{h.createdAt}</span>}
                                        </div>
                                        {h.exchanges.length > 0 && (
                                            <div className="xc-version-exchanges">
                                                {h.exchanges.map((x) => (
                                                    <Link key={x.exchangeId} to={`/exchange?id=${x.exchangeId}`} className="xc-version-exchange-link">
                                                        ↳ exchange with {x.accepterName || 'a member'}
                                                    </Link>
                                                ))}
                                            </div>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
}

export default OpeningPage;
