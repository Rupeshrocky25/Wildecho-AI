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
const js = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React, esModuleInterop: true }
}).outputText;
const panelModule = new Module(filename, module);
panelModule.filename = filename;
panelModule.paths = Module._nodeModulePaths(path.dirname(filename));
panelModule._compile(js, filename);
const { LabelReviewPanel } = panelModule.exports;
const record = JSON.parse(fs.readFileSync(path.join(root, 'docs/label-review-record.example.json'), 'utf8'));
const panel = renderToStaticMarkup(React.createElement(LabelReviewPanel, {
  record, canReview: true, action: null, onAction() {},
  reviewerId: '7', onReviewerId() {}, correctedLabel: '', onCorrectedLabel() {},
  reason: '', onReason() {}, onSubmit() {}, saving: false, message: ''
}));
const html = '<!doctype html><html><head><meta charset="utf-8"><style>' +
  '*{box-sizing:border-box}body{margin:0;background:#07111d;color:#e8f2fa;font:18px/1.4 system-ui,sans-serif}' +
  'main{max-width:1000px;margin:28px auto;padding:0 24px}h1{font-size:29px;margin:0}p{color:#b9cbd9}' +
  'section{padding:22px!important}section strong,section h3{font-size:22px}button{background:#174f59;color:white;border:1px solid #56c7c0;border-radius:6px;padding:10px 20px;font:inherit}' +
  'dl{font-size:16px!important;grid-template-columns:210px minmax(0,1fr)!important;gap:7px 16px!important}dt{color:#9dd9df}dd{margin:0;overflow-wrap:anywhere}h3{margin:15px 0 0}' +
  '</style></head><body><main><h1>WildEcho AI — Label review</h1><p>Rendered reviewer panel · Synthetic example record</p>' +
  panel + '</main></body></html>';
fs.writeFileSync(process.argv[2] || path.join(root, 'label-review-preview.html'), html);
