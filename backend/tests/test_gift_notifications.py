from tests.test_rewards import promote
from app.services.reward_extras import ARTIST_CODES


def test_admin_set_gift_is_private_grouped_and_not_duplicated(client,make_user):
    admin=make_user('gift_admin');promote(client,'gift_admin')
    user=make_user('gift_receiver')
    outsider=make_user('gift_other')
    payload={'username':'gift_receiver','set_id':'artist','reason':'Внутренняя заметка'}
    assert client.post('/rewards/admin/grant-set',headers=admin,json=payload).status_code==200
    data=client.get('/notifications?kind=gift',headers=user).json()['items']
    assert len(data)==1
    n=data[0]
    assert n['type']=='gift' and not n['is_read']
    assert n['gift']['set_id']=='artist' and set(n['gift']['codes'])==set(ARTIST_CODES)
    assert n['gift']['name']=='Набор «Художник»'
    assert 'Внутренняя' not in str(n['gift'])
    assert n['actor']['username']=='gift_admin'
    assert client.get('/notifications?kind=gift',headers=outsider).json()['items']==[]
    assert client.post('/rewards/admin/grant-set',headers=admin,json=payload).status_code==200
    assert len(client.get('/notifications?kind=gift',headers=user).json()['items'])==1
    client.post('/notifications/read',headers=user)
    assert client.get('/notifications?kind=gift',headers=user).json()['items'][0]['is_read']
    exported=client.get('/settings/export?scope=all',headers=user).json()
    assert len(exported['gift_notifications'])==1
    assert 'gift_notifications' not in client.get('/settings/export?scope=public',headers=user).json()


def test_single_manual_gift_and_partial_set(client,make_user):
    admin=make_user('gift_parts_admin');promote(client,'gift_parts_admin')
    user=make_user('gift_parts_user')
    first={'username':'gift_parts_user','code':'artist_frame'}
    assert client.post('/rewards/admin/grant',headers=admin,json=first).status_code==200
    assert client.post('/rewards/admin/grant',headers=admin,json=first).status_code==200
    notices=client.get('/notifications?kind=gift',headers=user).json()['items']
    assert len(notices)==1 and notices[0]['gift']['set_id'] is None
    assert notices[0]['gift']['codes']==['artist_frame']
    assert client.post('/rewards/admin/grant-set',headers=admin,json={'username':'gift_parts_user','set_id':'artist'}).status_code==200
    notices=client.get('/notifications?kind=gift',headers=user).json()['items']
    assert len(notices)==2 and notices[0]['gift']['set_id']=='artist'
    assert client.post('/rewards/admin/grant',headers=user,json=first).status_code==403
