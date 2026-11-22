from uuid import uuid4

def test_personal_rating_is_idempotent_and_private(client,make_user):
    user=make_user('player_one')
    peer=make_user('player_two')
    body=dict(run_id=str(uuid4()),game='mines',outcome='won',moves=12,points=999999)
    r=client.post('/games/results',headers=user,json=body)
    assert r.status_code==200,r.text
    assert r.json()==dict(score=100,played=1,wins=1,points_per_win=100)
    assert client.post('/games/results',headers=user,json=body).json()['score']==100
    assert client.post('/games/results',headers=user,json={**body,'outcome':'lost'}).status_code==409
    assert client.get('/games/rating',headers=peer).json()['score']==0
    assert client.get('/games/rating').status_code==401
    for game in ('sudoku','solitaire','snake','2048','water'):
        assert client.post('/games/results',headers=user,json={**body,'run_id':str(uuid4()),'game':game}).status_code==200
    client.post('/games/results',headers=user,json={**body,'run_id':str(uuid4()),'outcome':'lost'})
    assert client.get('/games/rating',headers=user).json()==dict(score=600,played=7,wins=6,points_per_win=100)
    assert client.post('/games/results',headers=user,json={**body,'game':'unknown'}).status_code==422
    assert client.post('/games/results',headers=user,json={**body,'run_id':'invalid'}).status_code==422
    exported=client.get('/settings/export?scope=all',headers=user).json()
    assert len(exported['game_results'])==7
    assert 'game_results' not in client.get('/settings/export?scope=public',headers=user).json()
