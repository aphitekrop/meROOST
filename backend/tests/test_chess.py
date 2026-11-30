from sqlalchemy import select
from app.db import SessionLocal
from app.models import GameResult


def players(client,make_user):
    a,b=make_user('chess_white'),make_user('chess_black')
    for head,name in ((a,'chess_black'),(b,'chess_white')):
        r=client.post(f'/users/{name}/follow',headers=head)
        assert r.status_code in (200,204),r.text
    return a,b


def create(client,a,b,color='white'):
    r=client.post('/chess',headers=a,json={'username':'chess_black','color':color})
    assert r.status_code==201,r.text
    g=r.json()
    r=client.post(f"/chess/{g['id']}/action",headers=b,json={'action':'accept'})
    assert r.status_code==200,r.text
    return r.json()


def play(client,g,head,uci):
    r=client.post(f"/chess/{g['id']}/move",headers=head,json={'uci':uci,'version':g['version']})
    assert r.status_code==200,r.text
    return r.json()


def test_invite_permissions_checkmate_scores_and_emoji(client,make_user):
    a,b=players(client,make_user)
    outsider=make_user('chess_outsider')
    assert client.post('/chess',headers=a,json={'username':'chess_outsider','color':'white'}).status_code==403
    g=create(client,a,b)
    gid=g['id']
    assert client.post('/games/results',headers=a,json={'game':'mines','run_id':gid,'outcome':'won','moves':1}).status_code==409
    assert client.post(f'/chess/{gid}/move',headers=a,json={'uci':'e2e2','version':0}).status_code==422
    assert client.get(f'/chess/{gid}',headers=outsider).status_code==404
    notices=client.get('/notifications',headers=b,params={'kind':'chess'}).json()['items']
    assert notices[0]['chess']['id']==gid
    conversations=client.get('/conversations',headers=b).json()
    assert any('Приглашаю вас сразиться со мной!' in (c.get('last_message') or {}).get('text','') for c in conversations)
    assert client.post(f'/chess/{gid}/move',headers=b,json={'uci':'e7e5','version':0}).status_code==403
    assert client.post(f'/chess/{gid}/move',headers=a,json={'uci':'e2e5','version':0}).status_code==422
    reaction=client.post(f'/chess/{gid}/emoji',headers=a,json={'emoji':'👋'})
    assert reaction.status_code==200,reaction.text
    assert client.get(f'/chess/{gid}',headers=b).json()['emoji']['emoji']=='👋'
    assert client.post(f'/chess/{gid}/emoji',headers=a,json={'emoji':'👋'}).status_code==429
    for h,uci in [(a,'f2f3'),(b,'e7e5'),(a,'g2g4'),(b,'d8h4')]:
        g=play(client,g,h,uci)
    assert g['status']=='finished' and g['result']=='0-1'
    assert g['termination']=='checkmate'
    assert client.post(f'/chess/{gid}/action',headers=b,json={'action':'resign'}).status_code==409
    assert client.get('/games/rating',headers=b).json()['score']==100
    assert client.get('/games/rating',headers=a).json()['score']==0
    earned=client.get('/games/achievements',headers=b).json()['items']
    assert any(i['code']=='game_chess_first' and i['unlocked'] for i in earned)
    assert client.post('/games/results',headers=b,json={'game':'chess','run_id':gid,'outcome':'won','moves':4}).status_code==422
    async def count():
        async with SessionLocal() as db:
            return len((await db.scalars(select(GameResult).where(GameResult.run_id==gid))).all())
    assert client.portal.call(count)==2


def test_black_selection_draw_decline_and_stale_moves(client,make_user):
    a,b=players(client,make_user)
    g=create(client,a,b,'black')
    assert g['black']['username']=='chess_white'
    g=play(client,g,b,'e2e4')
    stale=client.post(f"/chess/{g['id']}/move",headers=a,json={'uci':'e7e5','version':0})
    assert stale.status_code==409
    offer=client.post(f"/chess/{g['id']}/action",headers=a,json={'action':'offer_draw'})
    assert offer.status_code==200
    same=client.post(f"/chess/{g['id']}/action",headers=a,json={'action':'accept_draw'})
    assert same.status_code==409
    end=client.post(f"/chess/{g['id']}/action",headers=b,json={'action':'accept_draw'})
    assert end.json()['result']=='1/2-1/2'
    g=client.post('/chess',headers=a,json={'username':'chess_black','color':'white'}).json()
    assert client.post('/chess',headers=a,json={'username':'chess_black','color':'black'}).status_code==409
    assert client.post(f"/chess/{g['id']}/action",headers=a,json={'action':'accept'}).status_code==409
    assert client.post(f"/chess/{g['id']}/action",headers=b,json={'action':'decline'}).json()['status']=='declined'
    conversations=client.get('/conversations',headers=a).json()
    assert any((c.get('last_message') or {}).get('text')=='Приглашение в шахматы отклонено.' for c in conversations)
    assert client.post(f"/chess/{g['id']}/action",headers=b,json={'action':'decline'}).status_code==409



def test_server_special_moves_and_resume(client,make_user):
    a,b=players(client,make_user)
    sequences=[['e2e4','a7a6','e4e5','d7d5','e5d6'],
        ['e2e4','e7e5','g1f3','b8c6','f1c4','g8f6','e1g1'],
        ['a2a4','h7h5','a4a5','h5h4','a5a6','h4h3','a6b7','h3g2','b7a8n']]
    for sequence in sequences:
        g=create(client,a,b)
        for i,uci in enumerate(sequence):
            g=play(client,g,a if i%2==0 else b,uci)
        resumed=client.get(f"/chess/{g['id']}",headers=b).json()
        assert resumed['fen']==g['fen'] and resumed['moves']==sequence
        r=client.post(f"/chess/{g['id']}/action",headers=a,json={'action':'resign'})
        assert r.status_code==200,r.text


def test_refusal_is_saved_when_creator_closes_messages(client,make_user):
    a,b=players(client,make_user)
    response=client.post('/chess',headers=a,json={'username':'chess_black','color':'white'})
    assert response.status_code==201,response.text
    game=response.json()
    changed=client.patch('/settings',headers=a,json={'messages_from':'nobody'})
    assert changed.status_code==200,changed.text
    refusal=client.post(f"/chess/{game['id']}/action",headers=b,json={'action':'decline'})
    assert refusal.status_code==200,refusal.text
    assert refusal.json()['status']=='declined'
    conversations=client.get('/conversations',headers=a).json()
    assert not any((c.get('last_message') or {}).get('text')=='Приглашение в шахматы отклонено.' for c in conversations)
