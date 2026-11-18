import assert from 'node:assert/strict';
import test from 'node:test';
import { inlineFormat } from './inlineFormat.js';

function readable(nodes) {
  return nodes.map(n => typeof n === 'string' ? n : n.literal ?? (n.closed
    ? `<${n.tag}>${readable(n.children)}</${n.tag}>` : n.marker + readable(n.children))).join('');
}
const format = text => readable(inlineFormat(text));
test('formatting, nested styles and original line breaks', () => {
  assert.equal(format('*а* **б** __в__ ~~г~~'), '<em>а</em> <strong>б</strong> <u>в</u> <del>г</del>');
  assert.equal(format('**жирный *курсив***'), '<strong>жирный <em>курсив</em></strong>');
  assert.equal(format('***оба***'), '<strong><em>оба</em></strong>');
  assert.equal(format('**а\nб**'), '<strong>а\nб</strong>');
});
test('links and mentions remain intact inside formatting', () => {
  assert.equal(format('**https://example.com/a_b**.'), '<strong>https://example.com/a_b</strong>.');
  assert.equal(format('**https://example.com/a_b**'), '<strong>https://example.com/a_b</strong>');
  assert.equal(format('__[@some_user](https://example.com)__'), '<u>[@some_user](https://example.com)</u>');
  assert.equal(format('https://example.com/a__b?q=~~value'), 'https://example.com/a__b?q=~~value');
  assert.equal(format('**[ссылка](https://example.com/a__b)**'), '<strong>[ссылка](https://example.com/a__b)</strong>');
});
test('unmatched, escaped and whitespace markers stay readable; HTML is plain text', () => {
  assert.equal(format('**нет конца'), '**нет конца');
  assert.equal(format('\\*обычный\\* \\_\\_текст\\_\\_'), '*обычный* __текст__');
  assert.equal(format('* пробел *'), '* пробел *');
  assert.equal(format('some__file__name ****'), 'some__file__name ****');
  assert.equal(format('<script>alert(1)</script>'), '<script>alert(1)</script>');
  assert.doesNotThrow(() => inlineFormat('*a **b __c ~~d '.repeat(2000)));
});
