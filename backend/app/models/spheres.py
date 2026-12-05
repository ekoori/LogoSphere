import uuid
import logging
import os
from datetime import datetime
import base64

from app.db import session as cassandra_session
from app.utils import ai_pictures, image_store

from app.utils.names import resolve_user_names as _resolve_user_names, dedupe as _dedupe
from app.utils.demo import agent_ids


class Sphere:
    def __init__(self, sphere_id, name, description, meaning_graph, location, image, admin1, participants, alliances, projects, values, member_roles=None, is_sandbox=False, is_public=False, join_policy=None, has_image=None,
                 decision_policy=None, is_demo=False, image_object=None, place=None, link_policy=None):
        self.image_object = image_object
        # Who a direct link to something in it shows that thing to: 'anyone'
        # (what it is, never who; the default) or 'members' (app/utils/links.py).
        self.link_policy = link_policy or 'anyone'
        self.place = place          # JSON (app/utils/places.py); never in to_dict
        self.sphere_id = sphere_id
        self.name = name
        self.description = description
        self.meaning_graph = meaning_graph
        self.location = location
        self.image = image
        self.admin1 = admin1
        self.participants = participants
        self.alliances = alliances
        self.projects = projects
        self.values = values
        self.member_roles = member_roles or {}
        # Governance flags (Phase 5): a sandbox sphere auto-enrolls every new
        # user; a public sphere is viewable by logged-out visitors.
        self.is_sandbox = bool(is_sandbox)
        self.is_public = bool(is_public)
        # A demo sphere's members are AI personas (see app/utils/demo.py);
        # everything in it is labelled Demo.
        self.is_demo = bool(is_demo)
        self.join_policy = join_policy or 'open'
        # How proposals pass in this sphere's liquid-democracy votes.
        self.decision_policy = decision_policy or 'majority'
        # has_image is a stored flag so list endpoints can skip the blob column
        # entirely (Cassandra can't test blob presence without reading it).
        self._has_image = has_image

    def members_list(self):
        """[{id, name, role}] for the sphere — participants are stored as bare
        UUIDs, so names are resolved from the users table. admin1 is 'admin'."""
        pids = _dedupe(self.participants or [])
        names = _resolve_user_names(pids)
        roles = self.member_roles or {}
        out = []
        for pid in pids:
            role = roles.get(pid) or ('admin' if self.admin1 and pid == self.admin1 else 'member')
            out.append({'id': str(pid), 'name': names.get(pid, 'Member'), 'role': role,
                        'is_agent': pid in agent_ids()})
        return out

    def to_dict(self, include_members=False, include_image=True):
        d = {
            'sphere_id': str(self.sphere_id),
            'name': self.name,
            'description': self.description,
            'meaning_graph': self.meaning_graph,
            'location': self.location,
            'has_image': bool(self.image) if self._has_image is None else bool(self._has_image),
            'image_is_ai': ai_pictures.is_ai_key(self.image_object),
            'image': (base64.b64encode(self.image).decode('utf-8') if self.image else None) if include_image else None,
            'admin1': str(self.admin1),
            'participants': self.participants,
            'member_count': len(_dedupe(self.participants or [])),
            'alliances': self.alliances,
            'projects': self.projects,
            'values': self.values,
            'is_sandbox': self.is_sandbox,
            'is_public': self.is_public,
            'is_demo': self.is_demo,
            'join_policy': self.join_policy,
            'decision_policy': self.decision_policy,
            'link_policy': self.link_policy,
        }
        if include_members:
            d['members'] = self.members_list()
        return d

    @classmethod
    def create(cls, data, admin1):
        sphere_id = uuid.uuid4()
        name = data['name']
        description = data['description']
        meaning_graph = data['meaning_graph']
        location = data['location']
        image = data['image']
        participants = [admin1]
        alliances = data.get('alliances', [])
        projects = data.get('projects', [])
        values = data.get('values', [])
        logging.info(f'Creating sphere with sphere_id: {sphere_id}')

        query = """
        INSERT INTO spheres (sphere_id, name, description, meaning_graph, location, image, admin1, participants, alliances, projects, values, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        cassandra_session.execute(query, (sphere_id, name, description, meaning_graph, location, None, admin1, participants, alliances, projects, values, datetime.utcnow()))
        cls.remember_member(sphere_id, admin1)
        if image:
            cls.set_image(sphere_id, image)     # the bucket (or the blob column), and has_image

        return cls(sphere_id, name, description, meaning_graph, location, image, admin1, participants, alliances, projects, values)

    @classmethod
    def set_image(cls, sphere_id, image_bytes):
        obj, blob = image_store.store(image_bytes, 'banner')
        ai_pictures.note_upload(image_bytes, obj)
        cassandra_session.execute(
            "UPDATE spheres SET image = %s, image_object = %s, has_image = true WHERE sphere_id = %s",
            [blob, obj, sphere_id]
        )

    @classmethod
    def get_image(cls, sphere_id):
        """Just the image bytes for one sphere (served via a dedicated GET so
        the spheres list needn't carry every banner blob)."""
        row = cassandra_session.execute(
            "SELECT image, image_object FROM spheres WHERE sphere_id = %s", [sphere_id]
        ).one()
        return image_store.fetch(getattr(row, 'image_object', None), row.image) if row else None

    @classmethod
    def set_role(cls, sphere_id, target_uuid, role):
        """Set a member's role in the sphere (e.g. promote to 'admin')."""
        cassandra_session.execute(
            "UPDATE spheres SET member_roles = member_roles + %s WHERE sphere_id = %s",
            [{target_uuid: role}, sphere_id]
        )

    @classmethod
    def admin_ids(cls, sphere_id):
        """Set of user ids allowed to administer the sphere (admin1 + role=admin)."""
        row = cassandra_session.execute(
            "SELECT admin1, member_roles FROM spheres WHERE sphere_id = %s", [sphere_id]
        ).one()
        if not row:
            return set()
        admins = {row.admin1} if row.admin1 else set()
        for uid, r in (getattr(row, 'member_roles', None) or {}).items():
            if r == 'admin':
                admins.add(uid)
        return admins

    @classmethod
    def join(cls, sphere_id, user_uuid):
        """Add user as a participant. Returns already_member=True if already in."""
        result = cassandra_session.execute(
            "SELECT participants FROM spheres WHERE sphere_id = %s", [sphere_id]
        ).one()
        if result and result.participants and user_uuid in result.participants:
            cls.remember_member(sphere_id, user_uuid)
            return True
        cassandra_session.execute(
            "UPDATE spheres SET participants = participants + %s WHERE sphere_id = %s",
            [[user_uuid], sphere_id]
        )
        # After the sphere's own list: a lookup row is only ever trusted once that says so.
        cls.remember_member(sphere_id, user_uuid)
        return False

    @classmethod
    def set_governance(cls, sphere_id, is_sandbox=None, is_public=None, is_demo=None):
        """Update a sphere's governance flags. Only the flags passed (non-None)
        are written, so callers can update sandbox/public independently."""
        sets, params = [], []
        if is_sandbox is not None:
            sets.append("is_sandbox = %s")
            params.append(bool(is_sandbox))
        if is_public is not None:
            sets.append("is_public = %s")
            params.append(bool(is_public))
        if is_demo is not None:
            sets.append("is_demo = %s")
            params.append(bool(is_demo))
        if not sets:
            return
        params.append(sphere_id)
        cassandra_session.execute(
            f"UPDATE spheres SET {', '.join(sets)} WHERE sphere_id = %s", params)

    @classmethod
    def sandbox_ids(cls):
        """List of (sphere_id) for spheres flagged as sandboxes — every new user
        is auto-enrolled into these on registration."""
        rows = cassandra_session.execute("SELECT sphere_id, is_sandbox FROM spheres")
        return [r.sphere_id for r in rows if getattr(r, 'is_sandbox', False)]

    @classmethod
    def get_by_id(cls, sphere_id):
        """Full sphere by id, including governance flags. Returns None if absent."""
        try:
            sid = sphere_id if isinstance(sphere_id, uuid.UUID) else uuid.UUID(str(sphere_id))
        except (ValueError, TypeError):
            return None
        row = cassandra_session.execute(
            f"SELECT {cls._COLS} FROM spheres WHERE sphere_id = %s", [sid]).one()
        return cls._from_row(row) if row else None

    # Every column except the banner blob - lists and detail never need it.
    _COLS = ("sphere_id, name, description, meaning_graph, location, admin1, participants, "
             "alliances, projects, values, member_roles, is_sandbox, is_public, join_policy, has_image, decision_policy, "
             "is_demo, image_object, place, link_policy")

    @classmethod
    def _from_row(cls, row):
        return cls(
            sphere_id=row.sphere_id, name=row.name, description=row.description,
            meaning_graph=row.meaning_graph, location=row.location, image=None,
            admin1=row.admin1, participants=row.participants, alliances=row.alliances,
            projects=row.projects, values=row.values,
            member_roles=getattr(row, 'member_roles', None),
            is_sandbox=getattr(row, 'is_sandbox', False),
            is_public=getattr(row, 'is_public', False),
            join_policy=getattr(row, 'join_policy', None),
            has_image=getattr(row, 'has_image', None),
            decision_policy=getattr(row, 'decision_policy', None),
            is_demo=getattr(row, 'is_demo', False),
            image_object=getattr(row, 'image_object', None),
            place=getattr(row, 'place', None),
            link_policy=getattr(row, 'link_policy', None))

    @classmethod
    def get_all(cls):
        """All spheres without their banner blobs (see has_image)."""
        seen, out = set(), []
        for row in cassandra_session.execute(f"SELECT {cls._COLS} FROM spheres"):
            if row.sphere_id in seen:
                continue
            seen.add(row.sphere_id)
            out.append(cls._from_row(row))
        return out

    @classmethod
    def member_sphere_ids(cls, user_id):
        """Set of sphere_ids the given user participates in. Used to gate
        sphere-scoped openings/alliances/projects to members only."""
        if not user_id:
            return set()
        try:
            uid = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
        except (ValueError, TypeError):
            return set()
        # memberships_by_member names the candidates; each is confirmed against the sphere's own list, so someone
        # who left (or a sphere that's gone) never counts. A missing row shuts out rather than lets in, and
        # start-up's repair puts it back.
        out = set()
        for r in cassandra_session.execute('SELECT sphere_id FROM memberships_by_member WHERE user_id = %s', [uid]):
            row = cassandra_session.execute('SELECT participants FROM spheres WHERE sphere_id = %s', [r.sphere_id]).one()
            if row and row.participants and uid in row.participants:
                out.add(r.sphere_id)
        return out

    MEMBERS_DDL = ('CREATE TABLE IF NOT EXISTS memberships_by_member ('
                   'user_id uuid, sphere_id uuid, PRIMARY KEY ((user_id), sphere_id))')

    @classmethod
    def ensure_lookup(cls):
        cassandra_session.execute(cls.MEMBERS_DDL)
        # Before any query lists it in _COLS.
        cassandra_session.execute('ALTER TABLE spheres ADD IF NOT EXISTS link_policy text')

    @classmethod
    def remember_member(cls, sphere_id, user_id):
        if sphere_id and user_id:
            cassandra_session.execute('INSERT INTO memberships_by_member (user_id, sphere_id) VALUES (%s, %s)',
                                      [user_id, sphere_id])

    @classmethod
    def repair_memberships(cls):
        """memberships_by_member checked against every sphere's own list: what start-up does."""
        want = {(uid, r.sphere_id) for r in cassandra_session.execute('SELECT sphere_id, participants FROM spheres')
                for uid in (r.participants or [])}
        have = {(r.user_id, r.sphere_id) for r in cassandra_session.execute('SELECT user_id, sphere_id FROM memberships_by_member')}
        for uid, sid in want - have:
            cls.remember_member(sid, uid)
        for uid, sid in have - want:
            cassandra_session.execute('DELETE FROM memberships_by_member WHERE user_id = %s AND sphere_id = %s', [uid, sid])
