import assert from 'node:assert/strict';
import fs from 'node:fs';

const root = new URL('../', import.meta.url);
const read = path => fs.readFileSync(new URL(path, root), 'utf8');
const example = JSON.parse(read('docs/label-review-record.example.json'));
const panel = read('frontend/src/components/LabelReviewPanel.tsx');
const service = read('backend/app/services/library_service.py');
const prNotes = read('README.md');
const fields = [
  'review_id', 'pattern_id', 'clip_id', 'action', 'reference_label',
  'previous_label', 'label', 'decision', 'reviewer_id', 'recorded_at', 'reason', 'provenance',
];

assert.deepEqual(Object.keys(example).sort(), [...fields].sort());
const provenanceFields = [
  'sample_clip_id', 'source', 'credit', 'permission_basis',
  'reference_label_source', 'handling_restrictions', 'sample_type',
  'scope_confirmation', 'workspace_approval',
];
// Check the nested record too, so extra location or filename fields fail verification.
assert.deepEqual(Object.keys(example.provenance).sort(), [...provenanceFields].sort());
for (const field of provenanceFields) {
  assert.ok(typeof example.provenance[field] === 'string' && example.provenance[field].length > 0,
    'Missing provenance value: ' + field);
}
assert.match(example.review_id, /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i);
assert.ok(Number.isSafeInteger(example.clip_id) && example.clip_id > 0);
assert.ok(example.reference_label === null || typeof example.reference_label === 'string');
assert.ok(['confirm', 'correct'].includes(example.action));
assert.ok(['confirmed', 'provisional'].includes(example.decision));
assert.ok(Number.isFinite(Date.parse(example.recorded_at)));
assert.ok(Number.isSafeInteger(example.reviewer_id) && example.reviewer_id > 0);

const reviewMethod = service.split('async def review_label(')[1]?.split('async def split_pattern(')[0];
assert.ok(reviewMethod, 'Review service method exists');
const recordBlock = reviewMethod.match(/record = \{([\s\S]*?)\n\s*\}/)?.[1];
assert.ok(recordBlock, 'Persisted record definition exists');
const persistedFields = [...recordBlock.matchAll(/"([a-z_]+)":/g)].map(match => match[1]);
assert.deepEqual(persistedFields.sort(), [...fields].sort());
assert.ok(reviewMethod.includes('records.append(record)'));
assert.ok(reviewMethod.includes('pattern.extra_metadata = meta'));
assert.ok(reviewMethod.includes('await self.session.commit()'));
for (const field of fields) {
  assert.ok(panel.includes('record.' + field), 'Panel missing ' + field);
  assert.ok(prNotes.includes('"' + field + '":'), 'README missing ' + field);
}
assert.ok(panel.includes('Confirm label') && panel.includes("onAction('confirm')"));
assert.ok(panel.includes('Correct label') && panel.includes("onAction('correct')"));

const report = [
  '# Label review evidence',
  '',
  'Result: PASS',
  '',
  'The example contains exactly these 12 fields:',
  fields.map(field => '- ' + field).join('\n'),
  '',
  'The provenance object contains exactly these fields:',
  provenanceFields.map(field => '- ' + field).join('\n'),
  '',
  'Checks performed:',
  '- Parsed the example JSON and checked field names and key value types.',
  '- Compared the example field names with the backend record definition.',
  '- Checked for the record append, metadata assignment and commit call.',
  '- Checked that the reviewer panel references every field and offers Confirm label and Correct label.',
  '- Checked that the README lists every field.',
  '- The exact top-level and nested field allowlists exclude location, coordinate, filename and path fields.',
  '',
  'The example is synthetic. These are source and example checks. They do not verify a live database transaction or a browser session.',
  '',
].join('\n');
fs.writeFileSync(new URL('docs/label-review-verification.md', root), report);
process.stdout.write(report);
