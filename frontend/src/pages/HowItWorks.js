// HowItWorks — the plain-language companion to About.
// About argues the philosophy (why meaning collapses, Thick Models of Value).
// This page skips the philosophy and just shows the mechanism: what you post,
// what happens, what you get. Written for someone hearing about LogoSphere
// for the first time in a community meeting, not someone reading a manifesto.

import React from 'react';
import { Link } from 'react-router-dom';
import '../styles/HowItWorks.css';

const TODAY = [
    {
        glyph: '💬',
        title: 'The group chat',
        note: 'Someone asks for a hand. Three people reply. By tomorrow it’s buried under forty other messages.',
    },
    {
        glyph: '📋',
        title: 'The spreadsheet',
        note: 'Somebody’s job to update it. They get busy. Six months later nobody trusts the numbers in it.',
    },
    {
        glyph: '🤝',
        title: 'A word of thanks',
        note: 'Real, and it matters in the moment — but by dinner, there’s no trace it happened at all.',
    },
];

const STEPS = [
    {
        title: 'Post it',
        desc: 'Need a hand, or got one to give? Say so in a sentence — an Offer or a Need. It shows up on your group’s board, not the whole internet.',
    },
    {
        title: 'Someone says yes',
        desc: 'A member of your group accepts. You work out the when and where together, same as you always would.',
    },
    {
        title: 'You do the thing',
        desc: 'Fix the fence, watch the kids, lend the drill, drive someone to an appointment — whatever it actually is, in real life, off the app.',
    },
    {
        title: 'Say thanks, both ways',
        desc: 'The person who was helped writes a Receipt — a real thank-you, not a star rating: what happened, what it meant, maybe a photo. The helper can leave a short note back.',
    },
    {
        title: 'It joins the trail',
        desc: 'That receipt becomes part of both people’s Meaning Trail — a running, visible record of what they’ve given and received in your group.',
    },
];

const TERMS = [
    { term: 'Offers & Needs', gloss: 'The board. Say what you can give, or what you’re looking for.' },
    { term: 'Sphere', gloss: 'Your group’s own space — the neighbourhood, the club, the congregation. Private to it unless you say otherwise.' },
    { term: 'Exchange', gloss: 'The record of one specific act of help, start to finish.' },
    { term: 'Receipt', gloss: 'A real thank-you with substance — what happened and what it meant. Not a star rating.' },
    { term: 'Meaning Trail', gloss: 'Your history — everything you’ve given and received, in order, visible to your group.' },
    { term: 'Value Card', gloss: 'Optional. A short note on what you personally care about, so people find kindred spirits, not just favours.' },
    { term: 'Alliance & Project', gloss: 'An alliance joins groups inside a sphere; a project gathers people around a piece of shared work.' },
    { term: 'Governance', gloss: 'How your group decides: anyone can propose a change, everyone can vote — or lend their vote to someone they trust.' },
    { term: 'Acknowledgement', gloss: 'A few public words of thanks on anyone’s trail, with value cards if you like. The trail’s owner can highlight them.' },
    { term: 'Meaning Graph', gloss: 'Everyone’s value cards as a map. Cards sit closer when they attend to the same things, and each link shows why.' },
    { term: 'Help, give, lend', gloss: 'What kind an opening is: time and help (with roughly how long it takes), a thing to give, or a thing to lend. A lent thing’s exchange finishes once it’s home.' },
    { term: 'Requirements & checklists', gloss: 'What an opening asks of whoever takes it up — “18 or older”, “bring gloves” — and a project’s or alliance’s own checklists and documents. You tick them as you accept: your word, not a check.' },
    { term: 'Events & announcements', gloss: 'What’s on, once or repeating, with who’s coming, spots for each date, a roster and checking in; and a short word from a group’s managers to its members.' },
    { term: 'Near you', gloss: 'Say where you are, as roughly as you like, and see what’s near as rough distances. Others find you only if you allow it.' },
    { term: 'Messages', gloss: 'Private, between two people. You can block and report. AI personas answer, and AI writes what they say.' },
    { term: 'Invitation', gloss: 'A link you share yourself, to LogoSphere or straight into a group. It works for two weeks.' },
    { term: 'Simple & Advanced', gloss: 'How much you’re shown. Simple keeps to giving, asking and thanking; switch whenever you like.' },
];

const COMPARE = [
    { name: 'Group chat', note: 'Fast to post. Gone by tomorrow. No record of what actually happened.' },
    { name: 'Nextdoor / Marketplace', note: 'Built for selling things and airing complaints — not for organised giving.' },
    { name: 'A spreadsheet', note: 'Someone has to maintain it by hand. Just numbers — no story behind them.' },
    { name: 'LogoSphere', note: 'Builds itself as help actually happens. The story stays attached to the record.', highlight: true },
];

const FAQ = [
    {
        q: 'Does money change hands?',
        a: 'No. LogoSphere is for help freely given — a fence fixed, a ride offered, an afternoon of childcare. If people sometimes call this a “gift economy,” that’s the plain meaning of the term: helping, no money involved.',
    },
    {
        q: 'Do I have to write a receipt every single time?',
        a: 'No — but it’s the whole mechanism. It’s how the person who helped actually gets seen, and how your group’s trail grows into something worth looking at.',
    },
    {
        q: 'Is any of this visible outside our group?',
        a: 'A sphere is private to the people in it, and nothing you post is searchable by strangers on the open internet. Three exceptions, all chosen: what you post to everyone is seen by every member; an opening you share with your other spheres shows there, without this sphere’s other people; and a sphere whose admin switches on “public activity” shows its projects, alliances and openings to anyone.',
    },
    {
        q: 'Is AI used here?',
        a: 'Only where it says so. It can help you word a value card or draw a picture, when you press its button, and it plays the labelled personas in demo spheres. Outside the demo spheres, pictures made with AI aren’t evidence: not receipt photos, not exchange pictures.',
    },
    {
        q: 'Will it email me?',
        a: 'Only what your account needs, like a password link, and the notifications you choose to get by email. Those are all off until you turn them on. Our email comes from no-reply@logosphere.earth.',
    },
    {
        q: 'What if I just want to watch for now?',
        a: 'That’s completely fine. You can see what’s being offered and needed before you ever post anything yourself.',
    },
    {
        q: 'What are the demo spheres, and who are the “AI personas”?',
        a: 'Practice spaces where you can try everything before bringing your group. Most of their members are AI characters with famous names playing everyday neighbours — every one is labelled “AI persona”, and nothing in a demo sphere is real. You can message them too: AI writes their answers.',
    },
    {
        q: 'Does LogoSphere check volunteers?',
        a: 'No. When you take up an opening you tick what it asks, and a tick is your own word: LogoSphere verifies nothing and asks for no proof. A group that must screen people — working with children, aged care — still does its own checks, as the law asks of it.',
    },
    {
        q: 'Is there a phone app?',
        a: 'Yes — an Android app does nearly everything the website does (invitation links open on the website). On other phones, the website works in your browser.',
    },
    {
        q: 'Can I leave a group, or delete my account?',
        a: 'Any time. Leave a group from its page; download your data or delete your account in Settings (or on the Me tab in the app).',
    },
    {
        q: 'Isn’t this just one more app to manage?',
        a: 'It’s meant to replace the digging-through-the-group-chat step, not add to it — one place where who-needs-what and who’s-already-helping actually lives.',
    },
];

const HowItWorks = () => {
    return (
        <div className="hiw-page">
            {/* ── Hero ─────────────────────────────────────────────────────── */}
            <header className="hiw-hero ts-rise">
                <div className="hiw-hero-trail" aria-hidden="true">
                    <svg viewBox="0 0 560 320" preserveAspectRatio="xMidYMid slice">
                        <path
                            className="hiw-trail-path"
                            d="M40 280 C 140 260, 120 190, 210 175 S 340 120, 320 70 S 460 30, 520 45"
                            fill="none"
                        />
                        <circle className="hiw-trail-dot" cx="40" cy="280" r="6" />
                        <circle className="hiw-trail-dot" cx="210" cy="175" r="6" style={{ animationDelay: '0.6s' }} />
                        <circle className="hiw-trail-dot" cx="320" cy="70" r="6" style={{ animationDelay: '1.2s' }} />
                        <circle className="hiw-trail-dot" cx="520" cy="45" r="6" style={{ animationDelay: '1.8s' }} />
                    </svg>
                </div>

                <p className="hiw-eyebrow">LogoSphere · in plain terms</p>
                <h1 className="hiw-hero-title">
                    Favors, <em>remembered</em> — <br />not lost in a chat thread.
                </h1>
                <p className="hiw-lead">
                    Every week your group asks for help, offers help, and says thanks — and then it
                    vanishes into a scroll of messages nobody will find again. LogoSphere gives that a
                    home: a simple way to ask, to offer, to say a real thank-you, and to keep a record
                    of it that your whole group can see growing.
                </p>
                <div className="hiw-hero-actions">
                    <a href="#trail" className="btn btn-accent">See how it works ↓</a>
                    <Link to="/about" className="hiw-hero-link">Want the bigger idea behind it? →</Link>
                </div>
            </header>

            {/* ── The gap ──────────────────────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 1 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">The real problem</span>
                    <h2>It isn’t the people. It’s the memory.</h2>
                </div>
                <p className="hiw-prose">
                    Most communities are already generous — help happens all the time. What’s missing
                    isn’t willingness, it’s a place for it to live afterward. Here’s where it usually
                    goes to die:
                </p>

                <div className="hiw-today-grid">
                    {TODAY.map((t) => (
                        <div key={t.title} className="hiw-today-card">
                            <span className="hiw-today-glyph" aria-hidden="true">{t.glyph}</span>
                            <h3>{t.title}</h3>
                            <p>{t.note}</p>
                        </div>
                    ))}
                </div>

                <div className="hiw-gap-fix">
                    <span className="hiw-gap-fix-arrow" aria-hidden="true">↓</span>
                    <p>One shared trail your whole group can actually see, that builds itself as help happens.</p>
                </div>
            </section>

            {/* ── The five steps ───────────────────────────────────────────── */}
            <section id="trail" className="hiw-section ts-rise" style={{ '--i': 2 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">How it actually works</span>
                    <h2>Five steps, start to finish</h2>
                </div>

                <ol className="hiw-steps">
                    {STEPS.map((s, i) => (
                        <li key={s.title} className="hiw-step" style={{ '--i': i }}>
                            <span className="hiw-step-marker">{i + 1}</span>
                            <div className="hiw-step-body">
                                <h3>{s.title}</h3>
                                <p>{s.desc}</p>
                            </div>
                        </li>
                    ))}
                </ol>
            </section>

            {/* ── Concrete walkthrough ─────────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 3 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">A real example</span>
                    <h2>Maria’s fence</h2>
                </div>
                <p className="hiw-prose">
                    Maria’s back fence has a hole a dog could get through. Tom, three doors down, is a
                    retired carpenter who’s handy with exactly this. Here’s what that looks like, start
                    to finish.
                </p>

                <div className="hiw-mock-row">
                    <div className="hiw-mock-card">
                        <span className="hiw-mock-label">1 · Maria posts a Need</span>
                        <div className="hiw-mock-inner">
                            <span className="hiw-mock-pill hiw-mock-pill--need">Need</span>
                            <p className="hiw-mock-title">Fence repair, west side</p>
                            <p className="hiw-mock-body">“One panel’s broken through — dog-sized hole. Any help this week appreciated!”</p>
                            <div className="hiw-mock-avatar-row">
                                <span className="hiw-mock-avatar" data-name="M">M</span>
                                <span className="hiw-mock-name">Maria · Oakview Neighbours</span>
                            </div>
                        </div>
                    </div>

                    <div className="hiw-mock-arrow" aria-hidden="true">→</div>

                    <div className="hiw-mock-card">
                        <span className="hiw-mock-label">2 · Tom accepts</span>
                        <div className="hiw-mock-inner">
                            <span className="hiw-mock-pill hiw-mock-pill--accept">Accepted</span>
                            <p className="hiw-mock-title">Tom can help</p>
                            <p className="hiw-mock-body">“Got a spare panel in the garage actually. Saturday morning work?”</p>
                            <div className="hiw-mock-avatar-row">
                                <span className="hiw-mock-avatar" data-name="T">T</span>
                                <span className="hiw-mock-name">Tom · confirmed</span>
                            </div>
                        </div>
                    </div>

                    <div className="hiw-mock-arrow" aria-hidden="true">→</div>

                    <div className="hiw-mock-card hiw-mock-card--receipt">
                        <span className="hiw-mock-label">3 · Maria’s Receipt</span>
                        <div className="hiw-mock-inner">
                            <span className="hiw-mock-pill hiw-mock-pill--receipt">✓ Receipt</span>
                            <p className="hiw-mock-body hiw-mock-quote">
                                “Fixed it in under two hours — and showed me how to do the next repair myself.
                                That’s the kind of neighbour I hope to be too.”
                            </p>
                            <div className="hiw-mock-avatar-row">
                                <span className="hiw-mock-avatar" data-name="M">M</span>
                                <span className="hiw-mock-name">Maria, about Tom</span>
                            </div>
                        </div>
                    </div>
                </div>

                <p className="hiw-story-outcome">
                    That’s it. Two neighbours, one fence, one honest thank-you — and now it’s a permanent
                    part of both of their trails, visible to everyone in Oakview Neighbours.
                </p>
            </section>

            {/* ── Glossary of mechanisms ───────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 4 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">The moving parts</span>
                    <h2>The words you’ll see in the app</h2>
                </div>

                <ul className="hiw-terms">
                    {TERMS.map((t) => (
                        <li key={t.term} className="hiw-term">
                            <h3>{t.term}</h3>
                            <p>{t.gloss}</p>
                        </li>
                    ))}
                </ul>
            </section>

            {/* ── Beyond one group ─────────────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 5 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">As your group grows</span>
                    <h2>Working together, deciding together</h2>
                </div>

                <div className="hiw-benefit-columns">
                    <div className="hiw-benefit-col">
                        <h3>Alliances and projects</h3>
                        <ul>
                            <li>Several groups in a sphere can form an alliance — a tool library run by three congregations, say.</li>
                            <li>A project gathers people around one piece of work, with its own offers, needs and trail.</li>
                            <li>A group can post an opening as itself, so the help is the group’s, not one person’s.</li>
                        </ul>
                    </div>
                    <div className="hiw-benefit-col">
                        <h3>Decisions without the politics</h3>
                        <ul>
                            <li>Anyone can propose a change — who can join, how decisions pass — or put a question to the group.</li>
                            <li>Everyone votes, or lends their vote to someone they trust; voting yourself always counts first.</li>
                            <li>When a policy proposal passes, LogoSphere applies it. No minutes to chase.</li>
                        </ul>
                    </div>
                </div>
            </section>

            {/* ── Volunteering ──────────────────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 5 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">For groups that need volunteers</span>
                    <h2>Rosters without the timesheets</h2>
                </div>

                <div className="hiw-benefit-columns">
                    <div className="hiw-benefit-col">
                        <h3>Before someone says yes</h3>
                        <ul>
                            <li>An opening says whether it’s help, a thing to give or a thing to lend — and for help, roughly how much time: “about 2 h a week”.</li>
                            <li>It can ask a few things first — “18 or older”, “bring gloves” — and carry a project’s checklist and its written guides.</li>
                            <li>Whoever takes it up ticks each one; the group’s managers see the ticks. A tick is the person’s word, not a check.</li>
                        </ul>
                    </div>
                    <div className="hiw-benefit-col">
                        <h3>On the day</h3>
                        <ul>
                            <li>An event can have spots for each date; once it’s full, people can still say maybe.</li>
                            <li>Organisers and that date’s people see the roster. Both sides check in: “I’m here”, and the organiser’s “came”.</li>
                            <li>Those going hear about it a day before and two hours before. No clocking on, no hour totals, no leaderboard.</li>
                        </ul>
                    </div>
                </div>
            </section>

            {/* ── Benefits: members / organizers ───────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 5 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">Why bother</span>
                    <h2>What you actually get out of it</h2>
                </div>

                <div className="hiw-benefit-columns">
                    <div className="hiw-benefit-col">
                        <h3>If you’re a member</h3>
                        <ul>
                            <li>Get recognised for what you actually did — not just a “like.”</li>
                            <li>Build a track record people in your group can see and trust.</li>
                            <li>No awkward conversation about money — it was never on the table.</li>
                            <li>Find people who care about the same things you do, not just favours.</li>
                        </ul>
                    </div>
                    <div className="hiw-benefit-col">
                        <h3>If you help run the group</h3>
                        <ul>
                            <li>Replace the WhatsApp archaeology with a place things actually live.</li>
                            <li>New members can see what your group does just by scrolling.</li>
                            <li>Ready-made evidence when you need to show real impact — a grant form, an annual report, a volunteer thank-you night.</li>
                            <li>Nobody has to be the one maintaining a spreadsheet by hand.</li>
                        </ul>
                    </div>
                </div>
            </section>

            {/* ── Comparison ────────────────────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 6 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">Not another app to manage</span>
                    <h2>How this is different</h2>
                </div>

                <div className="hiw-compare-list">
                    {COMPARE.map((c) => (
                        <div key={c.name} className={`hiw-compare-row ${c.highlight ? 'hiw-compare-row--highlight' : ''}`}>
                            <span className="hiw-compare-name">{c.name}</span>
                            <span className="hiw-compare-note">{c.note}</span>
                        </div>
                    ))}
                </div>
            </section>

            {/* ── FAQ ──────────────────────────────────────────────────────── */}
            <section className="hiw-section ts-rise" style={{ '--i': 7 }}>
                <div className="hiw-section-head">
                    <span className="hiw-kicker">Quick answers</span>
                    <h2>What people ask first</h2>
                </div>

                <div className="hiw-faq-list">
                    {FAQ.map((f) => (
                        <details key={f.q} className="hiw-faq-item">
                            <summary>
                                <span>{f.q}</span>
                                <span className="hiw-faq-icon" aria-hidden="true" />
                            </summary>
                            <p>{f.a}</p>
                        </details>
                    ))}
                </div>
            </section>

            {/* ── CTA ──────────────────────────────────────────────────────── */}
            <section className="hiw-join ts-rise" style={{ '--i': 8 }}>
                <p className="hiw-kicker">Bring it to your group</p>
                <h2>Try it with the people you already trust.</h2>
                <p className="hiw-prose hiw-prose--center">
                    Start small — one sphere, a handful of neighbours or members. The trail builds
                    itself from there.
                </p>
                <div className="hiw-join-actions">
                    <Link to="/register" className="btn btn-accent hiw-btn-lg">Join LogoSphere</Link>
                    <Link to="/about" className="btn btn-ghost hiw-btn-lg">Read the philosophy</Link>
                </div>
            </section>
        </div>
    );
};

export default HowItWorks;
