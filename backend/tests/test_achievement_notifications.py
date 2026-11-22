def test_achievement_inbox_backfill_dedup_and_privacy(client, make_user):
    user=make_user('award_inbox')
    other=make_user('award_other')
    journal=client.get('/achievements',headers=user).json()
    earned={a['code'] for a in journal['items'] if a['unlocked']}
    r=client.get('/notifications?kind=achievement',headers=user)
    assert r.status_code==200,r.text
    rows=r.json()['items']
    assert {n['achievement']['code'] for n in rows}==earned
    assert all(n['achievement']['unlocked'] and not n['is_read'] for n in rows)
    first_ids={n['id'] for n in rows}
    again=client.get('/notifications?kind=achievement',headers=user).json()['items']
    assert {n['id'] for n in again}==first_ids
    peer=client.get('/notifications?kind=achievement',headers=other).json()['items']
    assert not first_ids & {n['id'] for n in peer}
    client.post('/notifications/read',headers=user)
    assert all(n['is_read'] for n in client.get('/notifications?kind=achievement',headers=user).json()['items'])
