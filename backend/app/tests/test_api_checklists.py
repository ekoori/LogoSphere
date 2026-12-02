# Checklists (docs/plans/2026-12-02-volunteering-design.md, section 5): an alliance's or project's list of things to
# tick before taking part, made by its managers; an opening of the group carries one beside its own items, and the
# group's managers see who ticked what. The people are conftest's: Ada and Ben share Ada's sphere; Cy is outside it.
from test_api_documents import write
from test_api_sharing import post_opening
from test_api_volunteering import accept, confirm, opening


def make(person, group, title='Before a working bee', items=None):
    return person.post(f'/api/groups/{group}/checklists',
                       {'title': title, 'items': items if items is not None else ['18 or older']})


def test_managers_make_them_and_members_read(project):
    ada, ben, cy, sphere, pid = project['ada'], project['ben'], project['cy'], project['sphere'], project['project']
    assert ben.get(f'/api/groups/{pid}/checklists')[1] == {'checklists': [], 'can_manage': False}
    assert make(ben, pid)[0] == 403
    doc = write(ada, pid)[1]['document']
    status, made = make(ada, pid, title=' Before  a bee ',
                        items=['18 or older', {'words': " I've read  the safety note", 'document_id': doc['id']},
                               '', '18 or older'])
    assert status == 201, made
    assert made['checklist']['title'] == 'Before a bee'
    listed = ben.get(f'/api/groups/{pid}/checklists')[1]['checklists']
    assert [(i['words'], i['document_title']) for i in listed[0]['items']] == \
        [('18 or older', None), ("I've read the safety note", 'Site safety')]
    assert cy.get(f'/api/groups/{pid}/checklists')[0] == 403

    for group, items in ((sphere, ['x']), (pid, []), (pid, [f"item {n}" for n in range(21)]),
                         (pid, [{'words': 'Read it', 'document_id': 'nope'}]), (pid, [3])):
        assert make(ada, group, items=items)[0] == 400, (group, items)

    cid = made['checklist']['id']
    assert ben.patch(f'/api/checklists/{cid}', {'items': ['Mine']})[0] == 403
    status, saved = ada.patch(f'/api/checklists/{cid}', {'items': ['18 or older', 'Closed shoes']})
    assert status == 200 and [i['words'] for i in saved['checklist']['items']] == ['18 or older', 'Closed shoes']
    assert ben.delete(f'/api/checklists/{cid}')[0] == 403
    assert ada.delete(f'/api/checklists/{cid}')[0] == 200
    assert ben.get(f'/api/groups/{pid}/checklists')[1]['checklists'] == []
    assert ada.patch(f'/api/checklists/{cid}', {'items': ['Back']})[0] == 404


def test_an_opening_carries_one_and_managers_see_the_ticks(project):
    ada, ben, sphere, pid, name = project['ada'], project['ben'], project['sphere'], project['project'], \
        project['project_name']
    doc = write(ada, pid)[1]['document']
    cid = make(ada, pid, items=['18 or older', {'words': "I've read the safety note", 'document_id': doc['id']}])[1][
        'checklist']['id']
    assert ada.post('/api/openings', {'title': 'Checklist test elsewhere', 'sphere_id': str(sphere),
                                      'checklist_id': cid})[0] == 400       # not the project's opening
    oid = post_opening(ada, sphere, title='Checklist test bee', type='need', kind='help', project_name=name,
                       requirements=['Bring gloves', '18 or older'], checklist_id=cid)

    seen = opening(ben, oid)
    assert (seen['checklist']['id'], seen['checklist']['group_name']) == (cid, name)
    assert seen['checklist']['items'][1]['document_id'] == doc['id']
    assert 'attachable_checklists' not in seen
    assert [c['id'] for c in opening(ada, oid)['attachable_checklists']] == [cid]

    status, said = accept(ben, oid, ticks=['Bring gloves', '18 or older'])
    assert (status, said['missing']) == (400, ["I've read the safety note"]), said
    assert accept(ben, oid, ticks=['Bring gloves', '18 or older', "I've read the safety note"])[0] == 200
    ticks = opening(ada, oid)['acceptance_ticks'][str(ben.id)]
    assert ticks['missing'] == []
    assert sorted((t['words'], t['document_version']) for t in ticks['ticks']) == [
        ('18 or older', None), ('18 or older', None), ('Bring gloves', None), ("I've read the safety note", 1)]

    status, listed = ada.get(f'/api/groups/{pid}/ticks')
    assert status == 200, listed
    row, = listed['ticks']
    assert (row['person']['id'], row['opening']['title'], listed['next']) == (str(ben.id), 'Checklist test bee', None)
    assert len(row['ticks']) == 4
    assert ben.get(f'/api/groups/{pid}/ticks')[0] == 403

    # The checklist changes after they accepted: Confirm waits for the new item.
    ada.patch(f'/api/checklists/{cid}', {'items': ['18 or older', 'Closed shoes']})
    status, said = confirm(ada, oid, ben)
    assert (status, said['missing']) == (409, ['Closed shoes']), said
    assert accept(ben, oid, ticks=['Bring gloves', '18 or older', 'Closed shoes'])[0] == 200
    assert len(ada.get(f'/api/groups/{pid}/ticks')[1]['ticks']) == 1    # still one taking-part
    assert confirm(ada, oid, ben)[0] == 200

    # Removed: openings stop asking for it.
    assert ada.delete(f'/api/checklists/{cid}')[0] == 200
    assert opening(ben, oid)['checklist'] is None
    assert ada.patch(f'/api/openings/{oid}', {'checklist_id': None})[0] == 200
