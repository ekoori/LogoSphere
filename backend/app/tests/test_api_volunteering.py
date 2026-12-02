# Volunteering (docs/plans/2026-12-02-volunteering-design.md). V1: an opening says whether it is time and help, a
# thing to give or a thing to lend; help can say how much time it takes. `borrow` keeps working for older apps.
# V2: an opening's own requirements, ticked by whoever takes it up; Confirm waits for every tick.
# The people are conftest's: Ada and Ben share Ada's sphere.
from test_api_openings_feed import every_page, ids
from test_api_sharing import post_opening, two  # noqa: F401


def opening(person, oid):
    status, body = person.get(f'/api/openings/{oid}')
    assert status == 200, body
    return body


def test_kinds_and_time(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    help_ = post_opening(ada, sphere, title='Vol test working bee', type='need', kind='help',
                         time_commitment='  about   2 h a week ')
    give = post_opening(ada, sphere, title='Vol test spare seedlings', kind='give', time_commitment='an hour')
    lend = post_opening(ada, sphere, title='Vol test lend a drill', kind='lend')
    old = post_opening(ada, sphere, title='Vol test old loan', borrow=True)
    unsaid = post_opening(ada, sphere, title='Vol test unsaid')
    seen = {oid: opening(ben, oid) for oid in (help_, give, lend, old, unsaid)}
    assert (seen[help_]['kind'], seen[help_]['time_commitment'], seen[help_]['borrow']) == \
        ('help', 'about 2 h a week', False)
    assert (seen[give]['kind'], seen[give]['time_commitment']) == ('give', None)      # time is for help only
    assert (seen[lend]['kind'], seen[lend]['borrow']) == ('lend', True)
    assert (seen[old]['kind'], seen[old]['borrow']) == ('lend', True)                 # an older app's loan
    assert (seen[unsaid]['kind'], seen[unsaid]['borrow']) == (None, False)


def test_wrong_kinds_and_times_are_refused(people):
    ada, sphere = people['ada'], people['sphere']
    for body in ({'kind': 'money'}, {'kind': 'help', 'time_commitment': 'x' * 61},
                 {'kind': 'help', 'time_commitment': 4}, {'borrow': 'yes'}):
        status, said = ada.post('/api/openings', {'title': 'Vol test wrong', 'sphere_id': str(sphere), **body})
        assert status == 400, (body, said)


def test_editing_the_kind(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    oid = post_opening(ada, sphere, title='Vol test becomes help', kind='give')
    assert ada.patch(f'/api/openings/{oid}', {'kind': 'help', 'time_commitment': 'one-off, 4 h'})[0] == 200
    assert (opening(ben, oid)['kind'], opening(ben, oid)['time_commitment']) == ('help', 'one-off, 4 h')
    assert ada.patch(f'/api/openings/{oid}', {'borrow': True})[0] == 200               # an older app's loan box
    seen = opening(ben, oid)
    assert (seen['kind'], seen['borrow'], seen['time_commitment']) == ('lend', True, None)
    assert ada.patch(f'/api/openings/{oid}', {'borrow': False})[0] == 200               # unticked: a gift
    assert (opening(ben, oid)['kind'], opening(ben, oid)['borrow']) == ('give', False)
    assert ada.patch(f'/api/openings/{oid}', {'kind': 'help'})[0] == 200
    assert ada.patch(f'/api/openings/{oid}', {'kind': 'help'})[0] == 200               # no change is fine
    assert ben.patch(f'/api/openings/{oid}', {'kind': 'give'})[0] == 403


def test_the_list_filters_by_kind(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    help_ = post_opening(ada, sphere, title='Vol test filter help', kind='help')
    give = post_opening(ada, sphere, title='Vol test filter give', kind='give')
    lend = post_opening(ada, sphere, title='Vol test filter lend', kind='lend')
    found = {k: set(ids(every_page(ben, sphere=sphere, kind=k))) for k in ('help', 'give', 'lend', 'things')}
    assert help_ in found['help'] and not {give, lend} & found['help']
    assert give in found['give'] and lend in found['lend']
    assert {give, lend} <= found['things'] and help_ not in found['things']
    assert ben.get('/api/openings?limit=5&kind=money')[0] == 400


def accept(person, oid, **body):
    return person.post(f'/api/openings/{oid}/accept', body)


def confirm(provider, oid, accepter):
    return provider.post(f'/api/openings/{oid}/confirm', {'accepter_id': str(accepter.id)})


def test_requirements_are_ticked_to_take_part(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    oid = post_opening(ada, sphere, title='Vol test bee with requirements', type='need', kind='help',
                       requirements=['18 or older', '  Bring   gloves ', '', '18 or older'])
    assert opening(ben, oid)['requirements'] == ['18 or older', 'Bring gloves']

    status, said = accept(ben, oid)                                     # an app from before requirements
    assert status == 409 and 'Update the app' in said['message'], said
    status, said = accept(ben, oid, ticks=['18 or older'])
    assert (status, said['missing']) == (400, ['Bring gloves']), said
    assert accept(ben, oid, ticks=['18 or older', 'Bring gloves'])[0] == 200

    seen = opening(ada, oid)
    ticks = seen['acceptance_ticks'][seen['pending_acceptances'][0]['accepter_id']]
    assert sorted(t['words'] for t in ticks['ticks']) == ['18 or older', 'Bring gloves']
    assert ticks['missing'] == []

    # A new item after they accepted: Confirm waits until they tick it too.
    assert ada.patch(f'/api/openings/{oid}', {'requirements': ['18 or older', 'Bring gloves', 'Closed shoes']})[0] == 200
    status, said = confirm(ada, oid, ben)
    assert (status, said['missing']) == (409, ['Closed shoes']), said
    assert opening(ben, oid)['acceptance_ticks'][str(ben.id)]['missing'] == ['Closed shoes']
    assert accept(ben, oid, ticks=['Closed shoes'])[0] == 400           # every item, each time
    assert accept(ben, oid, ticks=['18 or older', 'Bring gloves', 'Closed shoes'])[0] == 200
    status, said = confirm(ada, oid, ben)
    assert status == 200, said

    for side in (ada, ben):
        status, seen = side.get(f'/api/exchange/{said["exchange_id"]}')
        assert status == 200, seen
        assert sorted(t['words'] for t in seen['exchange']['ticks']) == ['18 or older', 'Bring gloves', 'Closed shoes']
        assert 'take_part_id' not in seen['exchange']
    status, mine = ben.get('/api/account/export')
    assert status == 200
    assert any(oid == t['opening'] and len(t['ticked']) == 3 for t in mine['requirements_ticked'])


def test_an_opening_without_requirements_takes_no_ticks(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    oid = post_opening(ada, sphere, title='Vol test no requirements', kind='give')
    assert accept(ben, oid)[0] == 200                                   # older apps work as before
    assert confirm(ada, oid, ben)[0] == 200


def test_a_new_version_keeps_its_requirements(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    oid = post_opening(ada, sphere, title='Vol test ongoing lessons', kind='help', cadence='perpetual',
                       requirements=['Bring a notebook'])
    assert accept(ben, oid, ticks=['Bring a notebook'])[0] == 200
    assert confirm(ada, oid, ben)[0] == 200
    status, said = ada.patch(f'/api/openings/{oid}', {'title': 'Vol test ongoing lessons, Tuesdays'})
    assert status == 200 and said['versioned'], said
    assert opening(ben, said['service']['service_id'])['requirements'] == ['Bring a notebook']


def test_wrong_requirements_are_refused(people):
    ada, ben, sphere = people['ada'], people['ben'], people['sphere']
    for wrong in ([f'item {i}' for i in range(21)], ['x' * 201], 'Bring gloves', [3]):
        status, said = ada.post('/api/openings', {'title': 'Vol test wrong requirements', 'sphere_id': str(sphere),
                                                  'requirements': wrong})
        assert status == 400, (wrong, said)
    oid = post_opening(ada, sphere, title='Vol test ticks wrong', requirements=['Bring gloves'])
    assert accept(ben, oid, ticks='Bring gloves')[0] == 400
    assert ada.patch(f'/api/openings/{oid}', {'requirements': [f'n{i}' for i in range(21)]})[0] == 400
