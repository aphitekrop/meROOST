import test from 'node:test';
import assert from 'node:assert/strict';
import { textLink } from '../src/textLinks.js';
const origin = 'https://meroost.duckdns.org';
test('rules stay in the current app session, preserving query and fragment', () => {
 const link = textLink(origin + '/terms?source=post#rules', origin);
 assert.equal(link.internal, true);
 assert.equal(link.to, '/terms?source=post#rules');
});
test('punctuation and Markdown closing brackets do not become part of URLs', () => {
 assert.equal(textLink(origin + '/terms).', origin).href, origin + '/terms');
 assert.equal(textLink(origin + '/terms).', origin).suffix, ').');
 assert.equal(textLink('https://example.org/a(b)', origin).href, 'https://example.org/a(b)');
});
test('resources use real HTTP links rather than React routes', () => {
 for (const path of ['/android/roost-beta.apk', '/api/files/test.png', '/errors/preview.html']) assert.equal(textLink(origin + path, origin).internal, false);
 assert.equal(textLink('https://example.org/terms', origin).internal, false);
});
test('credentials and executable URL schemes are not turned into links', () => {
 assert.equal(textLink('javascript:alert(1)', origin), null);
 assert.equal(textLink('https://user:password@example.org/', origin), null);
});
