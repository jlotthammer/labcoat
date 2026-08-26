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
// Slice up to lineageCard: covers the renderer plus the pure view helpers.
// Function bodies are not evaluated, so declarations referencing DOM globals
// are safe as long as the tests only call the pure ones.
const start = source.indexOf('function esc(');
const end = source.indexOf('function lineageCard(');
assert.ok(start !== -1 && end > start, 'renderer functions not found in app.js');
const { renderMarkdown, renderInlineMarkdown, splitCsvLine, csvTable, subsectionText, withoutSubsection } = new Function(
  `${source.slice(start, end)}\nreturn { renderMarkdown, renderInlineMarkdown, splitCsvLine, csvTable, subsectionText, withoutSubsection };`,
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
  // A repo-relative file path is an editor target, not an href; see the
  // source-path check below.
  assert.ok(renderInlineMarkdown('[r](notes/x.json)').includes('data-path="notes/x.json"'));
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

check('repo source paths become editor links, not hrefs', () => {
  const html = renderInlineMarkdown('see [decision_rule](analysis/audit.py:decision_rule)');
  assert.ok(html.includes('class="code-ref inline-code-ref"'));
  assert.ok(html.includes('data-path="analysis/audit.py"'));
  assert.ok(html.includes('data-symbol="decision_rule"'));
  assert.ok(!html.includes('href='), 'source refs open via the editor handler, not href');
});

check('source path without a symbol still links', () => {
  const html = renderInlineMarkdown('[driver](scripts/run_full.sh)');
  assert.ok(html.includes('data-path="scripts/run_full.sh"'));
  assert.ok(!html.includes('data-symbol'));
});

check('URLs are not mistaken for source paths', () => {
  const html = renderInlineMarkdown('[report](https://example.org/report.html)');
  assert.ok(html.includes('href="https://example.org/report.html"'));
  assert.ok(!html.includes('code-ref'));
});

check('csv fields with commas and quotes survive', () => {
  assert.deepEqual(splitCsvLine('a,b,c'), ['a', 'b', 'c']);
  assert.deepEqual(splitCsvLine('"a,1",b'), ['a,1', 'b']);
  assert.deepEqual(splitCsvLine('"say ""hi""",b'), ['say "hi"', 'b']);
  assert.deepEqual(splitCsvLine('a,,c'), ['a', '', 'c']);
});

check('csv renders a table and escapes content', () => {
  const html = csvTable('k,silhouette\n30,0.0393\n<script>,x');
  assert.ok(html.includes('<th>k</th>'));
  assert.ok(html.includes('<td>0.0393</td>'));
  assert.ok(!html.includes('<script>'));
});

check('csv preview truncates and says so', () => {
  const rows = Array.from({length: 500}, (unused, i) => `${i},${i * 2}`).join('\n');
  const html = csvTable(`a,b\n${rows}`);
  assert.ok(/further rows not shown/.test(html));
  assert.equal((html.match(/<tr>/g) || []).length, 201, 'header + 200 rows');
});

check('subsectionText extracts one ### block', () => {
  const section = '### Plain-language summary\n\nplain words\n\n### Observation\n\ntechnical';
  assert.equal(subsectionText(section, 'Plain-language summary'), 'plain words');
  assert.equal(subsectionText(section, 'Observation'), 'technical');
  assert.equal(subsectionText(section, 'Nope'), '');
});

check('withoutSubsection removes exactly one block and keeps the rest', () => {
  const section = [
    'preamble line',
    '',
    '### Plain-language summary',
    '',
    'plain words',
    '',
    '### Observation',
    '',
    'technical detail',
    '',
    '### Limitations',
    '',
    'caveats',
  ].join('\n');
  const rest = withoutSubsection(section, 'Plain-language summary');
  assert.ok(!rest.includes('plain words'), 'the lifted block must not be repeated');
  assert.ok(rest.includes('preamble line'));
  assert.ok(rest.includes('technical detail'));
  assert.ok(rest.includes('caveats'));
  assert.ok(rest.includes('### Observation') && rest.includes('### Limitations'));
});

check('withoutSubsection is a no-op when the block is absent', () => {
  const section = '### Observation\n\nonly this';
  assert.equal(withoutSubsection(section, 'Plain-language summary'), section);
});

check('#### subheadings inside a block are not treated as separators', () => {
  const section = '### Plain-language summary\n\n#### aside\n\nplain\n\n### Observation\n\ntech';
  const rest = withoutSubsection(section, 'Plain-language summary');
  assert.ok(!rest.includes('aside'), 'the whole block goes, including its subheadings');
  assert.ok(rest.includes('tech'));
});

// --- pre-registration badge ---------------------------------------------------
// `state` is passed in rather than read from module scope, which lets the real
// function run against a stub.
const badgeScope = new Function('state',
  `${source.slice(start, end)}\nreturn { preregistrationBadge };`);

function badgeFor(experimentClass, known) {
  const { preregistrationBadge } = badgeScope({preregistration: {'x-1': known}});
  return preregistrationBadge({id: 'x-1', class: experimentClass});
}

check('a pre-registered confirmatory note is marked as such', () => {
  const html = badgeFor('CONFIRMATORY', true);
  assert.ok(html.includes('>pre-registered<'), html);
  assert.ok(html.includes('outcome-SUPPORTED'), html);
});

check('a confirmatory note that was not pre-registered is marked too', () => {
  const html = badgeFor('CONFIRMATORY', false);
  assert.ok(html.includes('>not pre-registered<'), html);
  assert.ok(html.includes('outcome-REJECTED'), html);
});

check('an unknowable answer shows nothing rather than an accusation', () => {
  assert.equal(badgeFor('CONFIRMATORY', null), '');
  assert.equal(badgeFor('CONFIRMATORY', undefined), '');
});

check('exploratory work is not asked to have prespecified anything', () => {
  assert.equal(badgeFor('EXPLORATORY', false), '');
});

console.log('\nall renderer checks passed');
