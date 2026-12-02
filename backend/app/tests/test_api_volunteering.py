# Volunteering (docs/plans/2026-12-02-volunteering-design.md). V1: an opening says whether it is time and help, a
# thing to give or a thing to lend; help can say how much time it takes. `borrow` keeps working for older apps.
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
