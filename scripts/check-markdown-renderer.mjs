// Self-check for the note markdown renderer in src/labcoat/static/app.js.
// Run: node scripts/check-markdown-renderer.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const source = readFileSync(join(root, 'src/labcoat/static/app.js'), 'utf8');

// The renderer is plain functions with no imports, so slicing them out and
// evaluating is enough to exercise the real code rather than a copy.
const start = source.indexOf('function esc(');
const end = source.indexOf('function experimentText(');
assert.ok(start !== -1 && end > start, 'renderer functions not found in app.js');
const { renderMarkdown, renderInlineMarkdown } = new Function(
  `${source.slice(start, end)}\nreturn { renderMarkdown, renderInlineMarkdown };`,
)();

function check(name, fn) {
  fn();
  console.log(`ok - ${name}`);
}

check('pipe table becomes a real table, not a run-on paragraph', () => {
  const html = renderMarkdown(
    ['| Gate | Result | Verdict |', '| --- | ---: | --- |', '| reinit | 0.3593 | **FAIL** |'].join('\n'),
  );
  assert.ok(html.includes('<table>'), 'expected a <table>');
  assert.ok(html.includes('<thead><tr><th>Gate</th>'), 'expected header cells');
  assert.ok(html.includes('<td style="text-align:right">0.3593</td>'), 'expected right alignment');
  assert.ok(html.includes('<strong>FAIL</strong>'), 'expected inline markdown inside cells');
  assert.ok(!html.includes('<p>|'), 'table must not fall through to a paragraph');
});

check('all alignment markers map correctly', () => {
  const html = renderMarkdown(['| a | b | c | d |', '| :-- | --: | :-: | --- |', '| 1 | 2 | 3 | 4 |'].join('\n'));
  assert.ok(html.includes('<td style="text-align:left">1</td>'));
  assert.ok(html.includes('<td style="text-align:right">2</td>'));
  assert.ok(html.includes('<td style="text-align:center">3</td>'));
  assert.ok(html.includes('<td>4</td>'), 'plain --- must not set alignment');
});

check('ragged rows are padded to the header width', () => {
  const html = renderMarkdown(['| a | b | c |', '| --- | --- | --- |', '| 1 |'].join('\n'));
  assert.equal((html.match(/<td/g) || []).length, 3);
});

check('escaped pipes stay inside their cell', () => {
  const html = renderMarkdown(['| expr | note |', '| --- | --- |', String.raw`| a \| b | ok |`].join('\n'));
  assert.ok(html.includes('<td>a | b</td>'), 'escaped pipe should not split the cell');
  assert.equal((html.match(/<td/g) || []).length, 2);
});

check('a table needs a delimiter row', () => {
  const html = renderMarkdown('| not | a table |\njust text');
  assert.ok(!html.includes('<table>'));
});

check('table terminates at a blank line', () => {
  const html = renderMarkdown(['| a |', '| --- |', '| 1 |', '', 'after'].join('\n'));
  assert.ok(html.includes('</table>'));
  assert.ok(html.includes('<p>after</p>'));
});

check('h1 and h2 render as headings', () => {
  assert.ok(renderMarkdown('# Title').includes('<h2>Title</h2>'));
  assert.ok(renderMarkdown('## Section').includes('<h3>Section</h3>'));
  assert.ok(renderMarkdown('### Sub').includes('<h4>Sub</h4>'));
});

check('nested lists nest instead of emitting <p> inside <ul>', () => {
  const html = renderMarkdown('- top\n  - nested\n- back');
  assert.ok(!/<ul>[^]*<p>/.test(html), 'no paragraph may appear inside a list');
  assert.ok(html.includes('<ul><li>top</li><ul><li>nested</li></ul><li>back</li></ul>'), html);
});

check('links render and unsafe schemes are stripped', () => {
  assert.ok(renderInlineMarkdown('[r](notes/x.json)').includes('<a href="notes/x.json">r</a>'));
  assert.ok(renderInlineMarkdown('[r](https://example.org)').includes('href="https://example.org"'));
  const bad = renderInlineMarkdown('[click](javascript:alert(1))');
  assert.ok(!bad.includes('<a'), 'javascript: URLs must not become links');
  assert.ok(bad.includes('click'), 'label text should survive');
});

check('html in note text stays escaped', () => {
  const html = renderMarkdown('| a |\n| --- |\n| <script>x</script> |');
  assert.ok(!html.includes('<script>'), 'script tags must be escaped');
  assert.ok(html.includes('&lt;script&gt;'));
});

check('code fences still win over table detection', () => {
  const html = renderMarkdown('```\n| a |\n| --- |\n```');
  assert.ok(html.includes('<pre><code>'));
  assert.ok(!html.includes('<table>'));
});

console.log('\nall renderer checks passed');
