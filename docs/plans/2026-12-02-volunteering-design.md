# Volunteering: kinds, requirements, documents, rosters: design and plan (2026-12-02)

Requested on 2026-12-02, after a look at how Australian volunteering hubs work (SEEK Volunteer, INVOLVE, Rosterfy)
and why organisations track volunteers. **Plan only: nothing is built yet.** Each stage ships on its own: server +
spec + tests, site, app, deploy, commit. Tick the boxes as they land.

## The requests, as understood

1. **Time commitment on a role.** An optional field on an opening: "about 2 h a week", "one-off, 4 h".
2. **Requirements to start an exchange.** Something the person taking up an opening must meet before the exchange
   starts.
3. **Time apart from things.** An opening says up front whether it is time and help or a thing, so the form for
   things stays short.
4. **Requirement checklists and documents.** Made by an alliance or a project. A checklist is put on an opening and
   ticked for each exchange; a document (a policy, detailed instructions) is attached to an opening, a project or an
   alliance. The member ticks each item and the group's admins see the ticks.
5. **Rosters.** Spots on an event ("we need 6 people Saturday") beside going/maybe/no; an event linked to an
   opening; managing who is on the roster; checking in; reminders to those going, by push and email.

## What is there now

- Openings: Offer or Need, one-time or ongoing (`cadence`), and a "lend" checkbox (`borrow`). Accepting is two-sided:
  the accepter's pending acceptance (`opening_acceptances`), then the poster's Confirm makes the exchange. Openings
  can be posted as a sphere, alliance or project. Editing one that has exchanges branches a new version.
- Receipts carry optional hours (`effort_hours`), never totalled: "hours given" is on the Meaning Graph's published
  never-counted list.
- Events (`app/utils/events.py`): a group's or anyone's, repeating, with going/maybe/no for each date
  (`event_replies`). No spots, no link to openings, no check-in, no reminders.
- Notifications push (FCM) and email (only topics someone chose). **Nothing runs on a timer** in the backend; the
  personas' director is its own systemd service.
- Neither the site nor the app renders formatted text (no markdown library on either).

## Decisions (answered 2026-12-02)

| Question | Answer |
|---|---|
| How an opening says time or thing | **Help / Give / Lend**: one three-way choice replaces the lend checkbox |
| How long a tick counts | **Every exchange**: ticks belong to one exchange and are ticked again each time |
| Sign-up and check-in for an event linked to an opening | **Both check in**: the person taps "I'm here", the organiser ticks who came; the record shows each mark |
| What a document is | **Text written in LogoSphere**: no files |
| What linking an event to an opening does | **Just a link**, shown on both pages. No sign-up through the opening, no exchanges made from check-ins |
| Who sees the roster | **Organisers and that date's participants** see the whole roster. No printing (yet) |
| Who makes checklists and documents | **Alliances and projects only**, not spheres |

## Design

### 1. Help, Give, Lend

- `services.kind`: `help`, `give` or `lend`, chosen first on the form: "Time and help", "A thing to give", "A thing
  to lend" (with Offer/Need: "I need help", "I'd like to borrow", ...).
- Help shows the time commitment, requirements, documents and event fields. Give and Lend show none of them.
- `borrow` stays in the API for apps already installed: `borrow: true` means `lend`, and `kind: lend` answers
  `borrow: true`.
- Existing openings: `borrow` ones become `lend`; the rest have no kind until their poster picks one when editing.
  The demo personas' openings get a kind from the director (demo content may be AI-made).
- Lists and search can filter by kind.

### 2. Time commitment

- `services.time_commitment`: free text, at most 60 characters, Help only, optional. The form offers quick picks:
  "One-off", "About 2 h a week", "A few hours a month", "Flexible".
- Free text on purpose: a structured number would invite totals.

### 3. Requirements, ticked for each exchange

- An opening can carry **its own items** (`services.requirements`, a short list of lines, e.g. "18 or older", "Bring
  gloves") and **at most one group checklist** (`services.checklist_id`, see 5).
- **Whoever takes up the opening ticks**, whichever way the help goes. Accepting shows every item; each must be
  ticked to send the acceptance. An item linked to a document opens it.
- The ticks belong to that one acceptance. They move onto the exchange when Confirm makes it and stay with it.
  Taking up the opening again (an ongoing one) means ticking again.
- **Confirm is refused** until every item of the acceptance is ticked. If the opening's items change before
  Confirm, the new items must be ticked first.
- Each tick stores the item's words and, for a document, which version, so the record says what was agreed even
  after the checklist changes.
- **A tick is the person's own word, not a check.** The form, the How it works page and the Terms say so: LogoSphere
  verifies nothing, and a group that must screen people (working with children, aged care) still does that itself.
  No proof is uploaded.

### 4. Documents

- Made and edited by an **alliance's or project's** managers; readable by whoever may see that group. Shown on the
  group's page (a Documents section) and on any opening that attaches it.
- Title (at most 120 characters) and body (at most 20,000), in a small set of formatting: headings (`#`), bullet and
  numbered lists, bold, links, paragraphs. The **server parses it into blocks** (heading, paragraph, list, link
  spans), so the site and the app draw the same thing without a markdown library and nothing unsafe gets through.
- Every save is a new version; older versions stay readable from the document ("Version 3, 2 Dec"). Removing a
  document hides it; ticks that named it keep their words.
- An opening attaches documents of a group it belongs to: posted as that group, or tagged with that project.

### 5. Checklists

- Made and edited by an **alliance's or project's** managers: a title and up to 20 items; an item may link one of the
  group's documents ("I've read the Site safety policy").
- Put on an opening by whoever posts it within that group (as for documents). One checklist per opening, besides
  the opening's own items.
- **Managers see the ticks**: on the group's management page, a Ticks tab lists each acceptance of the group's
  openings that used one of its checklists: who, which opening, each item ticked and when. Only that group's
  managers, the person who ticked and the opening's poster see them.

### 6. Events: spots, a link to an opening, the roster

- `events.spots`: how many people are needed **for each date**; empty means no limit. Going is refused once a date
  is full ("This date is full; you can say maybe"). No waiting list.
- **A Help opening can link one event** (`services.event_id`) its poster may manage. It is only a link, shown on both
  pages: the opening shows the event (next date, spots left) and the event shows the opening. Saying going stays on
  the event; taking up the opening stays an ordinary acceptance. Events carry no requirements of their own.
- **The roster** of a date: spots, who is going, maybe or can't, and their check-in marks. Seen whole by the event's
  organisers (whoever may manage it) and by that date's participants (whoever said going or maybe for it, or was
  checked in). Others still see who is going or maybe, as before; not who can't come, nor the check-ins.
- Organisers can take someone off a date (they are told) and write to everyone going (existing messages about an
  event).

### 7. Checking in, both ways

- From two hours before a date's start until twelve hours after its end:
  - the person taps **"I'm here"** (only if they said going or maybe);
  - an organiser ticks **"came"** beside a name on the roster, or adds a member who turned up without replying.
- `event_checkins` keeps each mark and its time. The roster shows "both", "they said" or "organiser said".
- Everyone with either mark is the date's on-site record, kept in the roster. Nothing is printed or downloaded (yet).
- Check-ins make no exchanges. No totals anywhere: not of check-ins, dates attended or hours.

### 8. Reminders

- To everyone **going** on a date: about 24 hours before and about 2 hours before. A change or cancellation already
  tells them (existing `event_changed`).
- Through `Notification.create`, so they push; by email only for those who choose the new topic "Event reminders".
- **A timer**: a systemd timer (`logosphere-reminders.timer`, every 5 minutes) runs `python -m app.jobs.reminders`.
  A sent-flag (`reminders_sent`, written with `IF NOT EXISTS`) stops a reminder going twice. The job needs a query
  table of dates coming up, not a read of the whole events table (the Cassandra audit's rule for new lists).

## Who sees what

| What | Who sees it |
|---|---|
| Kind, time commitment, the opening's own requirements | Whoever may see the opening |
| Documents and checklists | Whoever may see the group that made them |
| An acceptance's ticks | The person, the opening's poster, the managers of the group whose checklist it is |
| Roster and check-ins of a date | The event's organisers and that date's participants; others see who is going or maybe |

The data export holds a person's ticks and check-ins; deleting the account removes them (the roster then lacks that
person). Privacy and How it works say all this.

## Data

- `services`: `kind text`, `time_commitment text`, `requirements list<text>`, `checklist_id uuid`,
  `document_ids list<uuid>`, `event_id uuid`.
- `group_documents ((group_id), document_id)`: title, body, version, updated_at, updated_by, removed_at.
  `document_versions ((document_id), version)`: title, body, made_at, made_by.
- `group_checklists ((group_id), checklist_id)`: title, items (JSON: words, document_id), updated_at, updated_by,
  removed_at.
- `opening_acceptances` and `meaning_trail` gain `take_part_id uuid` (made at acceptance, copied to the exchange).
- `requirement_ticks ((take_part_id), item)`: words, document_id, document_version, ticked_at.
- `events`: `spots int`. `event_checkins ((event_id), on_day, user_id)`: self_at, organiser_at, organiser_id.
  `reminders_sent ((event_id, on_day), user_id, kind)`. A query table of event dates by day for the timer.
- Schema on production before the restart, CQL reserved words checked, as always.

## API (all in LogoSphereAPI.yaml)

- Openings: `kind`, `time_commitment`, `requirements`, `checklist_id`, `document_ids`, `event_id` on create, edit and
  read. The single opening read carries `acceptance_ticks` (by accepter: ticks, and what is still to tick) beside
  the acceptances, so the list and the read agree on those. `POST .../accept` takes `ticks`; sent again on a pending
  acceptance it ticks what was added since. An event's reads name the openings that link it.
- Documents: `GET|POST /api/groups/<id>/documents`, `GET|PATCH|DELETE /api/documents/<id>`
  (`?version=` to read an older one).
- Checklists: `GET|POST /api/groups/<id>/checklists`, `PATCH|DELETE /api/checklists/<id>`,
  `GET /api/groups/<id>/ticks` (managers; paged).
- Events: `spots` on create and edit; `GET /api/events/<id>/roster?day=` (organisers and participants);
  `POST /api/events/<id>/remove {day, user}`; `POST /api/events/<id>/checkin {day}` (self) or
  `{day, user, came}` (organiser).

## Apps already installed

0.4.1 (in Play review) knows none of this. The API only adds fields. Accepting an opening that has requirements, or
saying going to a full date, is refused with a message that says to update the app or use the website. 0.4.1 still
sends `borrow`, which keeps working.

## The personas

The director gives new openings a kind and, for Help, a time commitment. In demo spheres personas may tick, say going
and check in like members (AI content is allowed there and is labelled); elsewhere they never act. A demo project
gets a document, a checklist, a Help opening using both, and a weekly event with spots linked to it, so all of it can
be tried.

## Left out, on purpose

- Uploaded files and proof of checks (police checks, WWCC cards): sensitive, and a tick is the person's word.
- Clock-on and clock-off, timesheets, totals of hours or dates, leaderboards, dollar values, donor or CRM links.
- Signing up through an opening, exchanges made from check-ins, a printed or downloaded roster (for now).
- Waiting lists, calendar export, shift swaps.
- Checklists and documents for spheres: a sphere that needs one makes a project.

## Stages

- [x] V1 Help/Give/Lend and time commitment (server, spec, tests; site; app; deploy)
- [x] V2 The opening's own requirements, ticked for each exchange; Confirm gated
- [x] V3 Group documents: write, version, read; attach to openings
- [x] V4 Group checklists; on openings; managers' Ticks tab
- [x] V5 Event spots; the link between an event and a Help opening; the roster
- [x] V6 Check-in both ways
- [x] V7 Reminders: the timer, its query table, the "Event reminders" email topic
- [x] V8 Demo project, persona director, How it works, Privacy, Terms ("a tick is not a check")
- [x] V1–V5, V7, V8 seen on the phone, signed in on production (3 Dec): kinds and the Help filter, time commitment,
  ticks with "your tick is your word", the shift guide drawn from blocks, Charter's Documents and Checklists, the
  managers' Ticks, spots and the roster, the link on both pages, the "Event reminders" topic, the info pages
- [ ] V6 seen on the phone: "I'm here" and "Came" show only in a date's check-in window (first: the Tool library
  desk, Sat 5 Dec from 8:00 am)

## Rules that hold throughout

Schema before restart; check CQL reserved words. Every route in LogoSphereAPI.yaml. Tests on production under
keyspace_guard. New lists get a query table and a page API, never a whole-table read. New write routes need
`@validate_session`. Hours stay never totalled. Personas act only in demo spheres.
