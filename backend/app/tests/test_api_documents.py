# Documents (docs/plans/2026-12-02-volunteering-design.md, section 4): an alliance's or project's own pages,
# written by its managers, versioned, read by whoever may see the group, parsed into blocks by the server; openings
# of the group attach them. The people are conftest's: Ada and Ben share Ada's sphere; Cy is outside it.
import uuid

import pytest

from test_api_sharing import post_opening

BODY = ('# Before you start\n'
        'Wear **closed** shoes.\n'
        'See https://example.org/rules.\n'
        '\n'
        '- Gloves\n'
        '- Water\n'
        '\n'
        '1. Sign in\n'
        '2) Sign out\n'
        '\n'
        '[Map](https://example.org/map) and [no](javascript:alert(1))')


@pytest.fixture
def project(db, people):
    ada, sphere = people['ada'], people['sphere']
    name = f'Docs test project {uuid.uuid4().hex[:8]}'
    status, made = ada.post('/api/projects', {'name': name, 'description': 'x', 'sphere_id': str(sphere)})
    assert status == 201, made
    pid = uuid.UUID(made['project_id'])
    yield {**people, 'project': pid, 'project_name': name}
    for row in db.execute('SELECT document_id FROM group_documents WHERE group_id = %s', [pid]):
        db.execute('DELETE FROM document_versions WHERE document_id = %s', [row.document_id])
    db.execute('DELETE FROM group_documents WHERE group_id = %s', [pid])
    db.execute('DELETE FROM projects WHERE project_id = %s', [pid])


def write(person, group, title='Site safety', body=BODY):
    return person.post(f'/api/groups/{group}/documents', {'title': title, 'body': body})


def test_managers_write_and_members_read(project):
    ada, ben, cy, pid = project['ada'], project['ben'], project['cy'], project['project']
    status, listed = ben.get(f'/api/groups/{pid}/documents')
    assert (status, listed) == (200, {'documents': [], 'can_manage': False})
    assert write(ben, pid)[0] == 403                                    # a member, not who runs it
    status, made = write(ada, pid, title='  Site   safety ')
    assert status == 201, made
    doc = made['document']
    assert (doc['title'], doc['version'], made['can_manage']) == ('Site safety', 1, True)

    status, seen = ben.get(f'/api/documents/{doc["id"]}')
    assert status == 200 and not seen['can_manage']
    heading, words, bullets, numbers, links = seen['document']['blocks']
    assert heading == {'type': 'heading', 'level': 1, 'spans': [{'text': 'Before you start'}]}
    assert words['spans'] == [{'text': 'Wear '}, {'text': 'closed', 'bold': True}, {'text': ' shoes. See '},
                              {'text': 'https://example.org/rules', 'link': 'https://example.org/rules'},
                              {'text': '.'}]
    assert (bullets['ordered'], [i[0]['text'] for i in bullets['items']]) == (False, ['Gloves', 'Water'])
    assert (numbers['ordered'], [i[0]['text'] for i in numbers['items']]) == (True, ['Sign in', 'Sign out'])
    assert links['spans'][0] == {'text': 'Map', 'link': 'https://example.org/map'}
    assert not any('javascript' in (s.get('link') or '') for s in links['spans'])
    assert seen['group']['id'] == str(pid)

    assert cy.get(f'/api/documents/{doc["id"]}')[0] == 404             # outside its sphere
    assert cy.get(f'/api/groups/{pid}/documents')[0] == 403


def test_every_save_is_a_version(project):
    ada, ben, pid = project['ada'], project['ben'], project['project']
    doc = write(ada, pid)[1]['document']
    assert ben.patch(f'/api/documents/{doc["id"]}', {'body': 'Mine now'})[0] == 403
    status, saved = ada.patch(f'/api/documents/{doc["id"]}', {'body': 'Bring water.'})
    assert status == 200 and saved['document']['version'] == 2, saved
    assert ada.patch(f'/api/documents/{doc["id"]}', {'body': 'Bring water.'})[1]['document']['version'] == 2
    status, old = ben.get(f'/api/documents/{doc["id"]}?version=1')
    assert status == 200 and old['document']['body'] == BODY and old['document']['latest_version'] == 2
    assert [v['version'] for v in old['versions']] == [2, 1]
    assert ben.get(f'/api/documents/{doc["id"]}?version=x')[0] == 400
    assert [d['version'] for d in ben.get(f'/api/groups/{pid}/documents')[1]['documents']] == [2]

    assert ben.delete(f'/api/documents/{doc["id"]}')[0] == 403
    assert ada.delete(f'/api/documents/{doc["id"]}')[0] == 200
    assert ben.get(f'/api/documents/{doc["id"]}')[0] == 404
    assert ben.get(f'/api/groups/{pid}/documents')[1]['documents'] == []


def test_what_a_document_must_be(project):
    ada, sphere, pid = project['ada'], project['sphere'], project['project']
    assert write(ada, sphere)[0] == 400                                 # a sphere has none
    assert ada.get(f'/api/groups/{sphere}/documents')[1]['documents'] == []
    for title, body in (('', 'x'), ('x' * 121, 'x'), ('Fine', '   '), ('Fine', 'x' * 20_001), (3, 'x')):
        assert write(ada, pid, title=title, body=body)[0] == 400, (title, body[:10] if isinstance(body, str) else body)


def test_openings_of_the_group_attach_them(project):
    ada, ben, sphere, pid, name = project['ada'], project['ben'], project['sphere'], project['project'], project['project_name']
    doc = write(ada, pid)[1]['document']
    oid = post_opening(ada, sphere, title='Docs test working bee', kind='help', project_name=name,
                       document_ids=[doc['id']])
    seen = ben.get(f'/api/openings/{oid}')[1]
    assert seen['document_ids'] == [doc['id']]
    assert [(d['id'], d['title']) for d in seen['documents']] == [(doc['id'], 'Site safety')]
    assert 'attachable_documents' not in seen                           # only for who may change it
    offered = ada.get(f'/api/openings/{oid}')[1]['attachable_documents']
    assert [(d['id'], d['group_name']) for d in offered] == [(doc['id'], name)]

    status, said = ada.post('/api/openings', {'title': 'Docs test elsewhere', 'sphere_id': str(sphere),
                                              'document_ids': [doc['id']]})
    assert status == 400, said                                          # not the project's opening
    assert ada.post('/api/openings', {'title': 'Docs test wrong', 'sphere_id': str(sphere), 'project_name': name,
                                      'document_ids': ['nope']})[0] == 400

    assert ada.delete(f'/api/documents/{doc["id"]}')[0] == 200
    assert ben.get(f'/api/openings/{oid}')[1]['documents'] == []        # removed: no longer shown
    assert ada.patch(f'/api/openings/{oid}', {'document_ids': []})[0] == 200
    assert ben.get(f'/api/openings/{oid}')[1]['document_ids'] == []
