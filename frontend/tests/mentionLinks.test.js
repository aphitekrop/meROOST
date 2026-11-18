import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import vm from 'node:vm';
import { buildSync } from 'esbuild';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
const source = readFileSync(new URL('../src/components/Mentions.jsx', import.meta.url), 'utf8');
const component = source.slice(source.indexOf('export function MentionText'), source.indexOf('export default function MentionField'));
const code = buildSync({ stdin: { contents: 'import { Link, useLocation } from "react-router-dom";\nimport { textLink } from "./src/textLinks.js";\n' + component,
  resolveDir: new URL('..', import.meta.url).pathname, loader: 'jsx' }, bundle: true, platform: 'node', format: 'cjs', packages: 'external', jsx: 'automatic', write: false }).outputFiles[0].text;
const module = { exports: {} };
vm.runInNewContext(code, { URL, module, exports: module.exports, require: createRequire(new URL('../package.json', import.meta.url)), window: { location: { origin: 'https://meroost.duckdns.org' } } });
const render = (text, props = {}) => renderToStaticMarkup(React.createElement(MemoryRouter, null, React.createElement(module.exports.MentionText, { text, ...props })));
test('actual text renderer turns rules URL and Markdown into internal links', () => {
 assert.match(render('Правила https://meroost.duckdns.org/terms'), /href="\/terms"/);
 assert.match(render('[Правила](https://meroost.duckdns.org/terms)'), />Правила<\/a>/);
 assert.match(render('https://meroost.duckdns.org/terms).'), /href="\/terms"[^>]*>[^<]+<\/a>\)\./);
});
test('download URLs stay HTTP resources and mention allow-list remains effective', () => {
 assert.match(render('https://meroost.duckdns.org/android/roost-beta.apk'), /href="https:\/\/meroost.duckdns.org\/android\/roost-beta.apk"/);
 assert.doesNotMatch(render('@alice', { allowed: [] }), /<a /);
 assert.match(render('@alice', { allowed: ['alice'] }), /href="\/u\/alice"/);
});
