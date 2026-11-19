import test from 'node:test';
import assert from 'node:assert/strict';
import { build } from 'esbuild';
import { createRequire } from 'node:module';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

// Render the real component, including its existing links and mention permissions.
test('formatted user text renders safely and preserves link destinations', async () => {
  const result = await build({
    stdin: { contents: `
      import React from 'react';
      import { renderToStaticMarkup } from 'react-dom/server';
      import { MemoryRouter } from 'react-router-dom';
      import { MentionText } from './src/components/Mentions.jsx';
      export function render(text, allowed) {
        return renderToStaticMarkup(<MemoryRouter><MentionText text={text} allowed={allowed} /></MemoryRouter>);
      }`, resolveDir: fileURLToPath(new URL('..', import.meta.url)), loader: 'jsx' },
    bundle: true, platform: 'node', format: 'cjs', write: false, jsx: 'automatic',
    define: { 'import.meta.env': '{}' }, logLevel: 'silent',
  });
  const folder = mkdtempSync(join(tmpdir(), 'roost-render-'));
  const oldWindow = globalThis.window;
  try {
    globalThis.window = { location: { origin: 'https://meroost.duckdns.org' } };
    const path = join(folder, 'render.cjs');
    writeFileSync(path, result.outputFiles[0].text);
    const { render } = createRequire(import.meta.url)(path);
    assert.equal(render('**жирный *курсив***'), '<strong>жирный <em>курсив</em></strong>');
    assert.match(render('**#коты**'), /<strong><a class="hashtag" href="\/search\?tab=posts&amp;q=%23%D0%BA%D0%BE%D1%82%D1%8B"/);
    assert.doesNotMatch(render('слово#коты https://example.org/#коты'), /class="hashtag"/);
    assert.doesNotMatch(render('#' + 'a'.repeat(65)), /class="hashtag"/);
    assert.equal(render('__низ__ ~~нет~~'), '<u>низ</u> <del>нет</del>');
    assert.equal(render('<script>alert(1)</script>'), '&lt;script&gt;alert(1)&lt;/script&gt;');
    assert.match(render('**https://meroost.duckdns.org/terms**'), /<strong><a href="\/terms"/);
    assert.match(render('**https://meroost.duckdns.org/android/roost-beta.apk**'), /href="https:\/\/meroost.duckdns.org\/android\/roost-beta.apk"/);
    assert.match(render('*@some_user*', ['some_user']), /<em><a href="\/u\/some_user"/);
    assert.equal(render('*@some_user*', []), '<em>@some_user</em>');
    assert.doesNotMatch(render('[опасно](javascript:alert(1))'), /href="javascript:/);
  } finally {
    globalThis.window = oldWindow;
    rmSync(folder, { recursive: true, force: true });
  }
});
