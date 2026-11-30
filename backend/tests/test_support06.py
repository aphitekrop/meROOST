from datetime import datetime, timezone
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User
from app.services import roost_assistant


def set_role(client,name,role):
    async def change():
        async with SessionLocal() as db:
            user=await db.scalar(select(User).where(User.username==name))
            user.role=role
            await db.commit()
    client.portal.call(change)


def test_support_notifies_staff_and_counts_without_leaking_ticket(client,make_user):
    admin,mod,user=make_user('support_admin'),make_user('support_mod'),make_user('support_user')
    set_role(client,'support_admin','admin')
    set_role(client,'support_mod','moderator')
    baseline=client.get('/moderation/count',headers=admin).json()['count']
    response=client.post('/roost/support/open',headers=user)
    assert response.status_code==200,response.text
    cid=response.json()['id']
    assert client.get('/moderation/count',headers=admin).json()['count']==baseline+1
    for staff in (admin,mod):
        alerts=client.get('/notifications',headers=staff,params={'kind':'support'}).json()['items']
        assert len(alerts)==1 and alerts[0]['type']=='support'
    assert client.get('/notifications',headers=user,params={'kind':'support'}).json()['items']==[]
    sent=client.post(f'/conversations/{cid}/messages',headers=user,json={'text':'Секретное описание проблемы'})
    assert sent.status_code==201,sent.text
    alerts=client.get('/notifications',headers=admin,params={'kind':'support'}).json()['items']
    assert len(alerts)==1 and 'Секретное' not in str(alerts)
    assert client.post('/roost/support/close',headers=user).status_code==200
    assert client.get('/moderation/count',headers=admin).json()['count']==baseline
    set_role(client,'support_mod','user')
    assert client.get('/notifications',headers=mod,params={'kind':'support'}).json()['items']==[]


def test_reminders_command_with_me_profile_time_and_support_pause(client,make_user,monkeypatch):
    user=make_user('reminder_six')
    conv=next(c for c in client.get('/conversations',headers=user).json() if c['kind']=='roost')
    cid=conv['id']
    async def zone():
        async with SessionLocal() as db:
            u=await db.scalar(select(User).where(User.username=='reminder_six'))
            u.profile_timezone='Asia/Yekaterinburg'
            await db.commit()
    client.portal.call(zone)
    monkeypatch.setattr(roost_assistant,'now_utc',lambda:datetime(2026,11,30,12,0,tzinfo=timezone.utc))
    for text in ['напомни мне через 5 минут проверить пост','/напомни завтра в 9:00 открыть приложение']:
        r=client.post(f'/conversations/{cid}/messages',headers=user,json={'text':text})
        assert r.status_code==201,r.text
    reminders=client.get('/roost/reminders',headers=user).json()
    assert len(reminders)==2,reminders
    assert any(r['remind_at'].startswith('2026-11-30T12:05') for r in reminders)
    assert any(r['remind_at'].startswith('2026-12-01T04:00') for r in reminders)
    client.post('/roost/support/open',headers=user)
    client.post(f'/conversations/{cid}/messages',headers=user,json={'text':'напомни мне через 10 минут личная задача'})
    assert len(client.get('/roost/reminders',headers=user).json())==2
    monkeypatch.setattr(roost_assistant,'now_utc',lambda:datetime(2026,11,30,12,10,tzinfo=timezone.utc))
    client.portal.call(roost_assistant.fire_due)
    assert len(client.get('/roost/reminders',headers=user).json())==2
    client.post('/roost/support/close',headers=user)
    client.portal.call(roost_assistant.fire_due)
    assert len(client.get('/roost/reminders',headers=user).json())==1
    client.portal.call(roost_assistant.fire_due)
    assert len(client.get('/roost/reminders',headers=user).json())==1


def test_ai_status_does_not_hide_unavailable_reason(client,make_user,monkeypatch):
    from app.services import roost_ai
    monkeypatch.setattr(roost_ai,'_FILES',())
    monkeypatch.delenv('OPENROUTER_API_KEY',raising=False)
    monkeypatch.delenv('AI_ENABLED',raising=False)
    user=make_user('ai_status_six')
    status=client.get('/roost/ai',headers=user)
    assert status.status_code==200
    assert status.json()['available'] is False
    assert status.json()['unavailable_reason']
    assert client.put('/roost/ai',headers=user,json={'enabled':True,'consent':True}).status_code==503
