import test from 'node:test';
import assert from 'node:assert/strict';
import { registrationInvite, inviteHref } from './invites.js';
test('referral survives login/register navigation and invalid codes are rejected',()=>{
 global.window={location:{search:'?invite=friend_ab-12'}};
 assert.equal(registrationInvite(),'friend_ab-12');
 assert.equal(inviteHref('/login'),'/login?invite=friend_ab-12');
 window.location.search=new URL(inviteHref('/login'),'https://example.com').search;
 assert.equal(inviteHref('/register'),'/register?invite=friend_ab-12');
 window.location.search='?invite=%3Cscript%3E';assert.equal(registrationInvite(),null);
 assert.equal(inviteHref('/register'),'/register');
 delete global.window;
});
