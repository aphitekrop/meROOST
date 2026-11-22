def test_free_profile_fill_is_public_and_keeps_rewards_locked(client, make_user):
    user=make_user('base_owner')
    peer=make_user('base_viewer')
    for code in ('sky','lavender','mint','peach','slate','rose'):
        r=client.put('/rewards/selection',headers=user,json={'kind':'profile_base','code':code})
        assert r.status_code==200,r.text
        assert r.json()['equipped']['profile_base']==code
        public=client.get('/users/base_owner',headers=peer)
        assert public.status_code==200,public.text
        assert public.json()['cosmetics']['profile_base']==code
    assert client.put('/rewards/selection',headers=user,json={'kind':'profile_base','code':'beta_profile'}).status_code==422
    assert client.put('/rewards/selection',headers=user,json={'kind':'profile','code':'beta_profile'}).status_code==403
    r=client.put('/rewards/selection',headers=user,json={'kind':'profile_base','code':None})
    assert r.status_code==200 and 'profile_base' not in r.json()['equipped']
