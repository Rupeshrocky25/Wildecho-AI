const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Module = require('node:module');
const root = path.resolve(__dirname, '..');
const frontend = path.join(root, 'frontend');
const load = Module.createRequire(path.join(frontend, 'package.json'));
const ts = load('typescript');
const React = load('react');
const { renderToStaticMarkup } = load('react-dom/server');
const filename = path.join(frontend, 'src/components/LabelReviewPanel.tsx');
const source = fs.readFileSync(filename, 'utf8');
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React, esModuleInterop: true }
}).outputText;
const panelModule = new Module(filename, module);
panelModule.filename = filename;
panelModule.paths = Module._nodeModulePaths(path.dirname(filename));
panelModule._compile(js, filename);
const { LabelReviewPanel } = panelModule.exports;
const example = JSON.parse(fs.readFileSync(path.join(root, 'docs/label-review-record.example.json'), 'utf8'));
const props = {
  record: example, canReview: true, action: null, onAction() {},
  reviewerId: '7', onReviewerId() {}, correctedLabel: 'Indian Peafowl',
  onCorrectedLabel() {}, reason: 'incorrect_label', onReason() {},
  onSubmit() {}, saving: false, message: ''
};
const render = overrides => renderToStaticMarkup(React.createElement(LabelReviewPanel, { ...props, ...overrides }));
const html = render({});
for (const label of ['Confirm label', 'Correct label', 'Saved review record', 'Reference label', 'Clip ID', 'Reviewer ID', 'Recorded time (UTC)']) {
  assert.ok(html.includes(label), 'Missing rendered label: ' + label);
}
for (const value of [...Object.values(example).filter(v => typeof v !== 'object'), ...Object.values(example.provenance)]) {
  assert.ok(html.includes(String(value)), 'Missing rendered example value: ' + value);
}
assert.ok(render({ action: 'confirm' }).includes('Save confirmation'));
const correction = render({ action: 'correct' });
assert.ok(correction.includes('Corrected label') && correction.includes('Save correction'));
assert.ok(correction.includes('Reviewer ID') && correction.includes('Reason'));
assert.ok(render({ canReview: false }).includes('disabled'));
assert.ok(render({ record: { ...example, reference_label: null } }).includes('Not available'));
assert.ok(!/latitude|longitude|recording_location|file_path/i.test(html));
const report = [
  '# Rendered label review panel verification', '',
  'Result: PASS', '',
  '- Rendered the production React component with the synthetic example.',
  '- Confirm and Correct buttons and all example values appeared in the HTML.',
  '- Confirmation and correction forms rendered their respective save actions.',
  '- Unavailable reviews rendered disabled controls.',
  '- A missing reference label rendered as Not available.',
  '- The example HTML contained no location fields.', '',
  'This is a server-rendered component check. It does not exercise browser clicks, API requests or a live database.',
  ''
].join('\n');
fs.writeFileSync(path.join(root, 'docs/label-review-panel-verification.md'), report);
process.stdout.write(report);
