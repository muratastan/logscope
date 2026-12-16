// Portable source-level JSX parse check, also runnable from the project root.
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import fs from 'node:fs';
import path from 'node:path';
const require = createRequire(import.meta.url);
let ts;
try {
  ts = require('typescript');
} catch {
  try {
    const globalRoot = execFileSync('npm', ['root', '-g'], {encoding:'utf8'}).trim();
    ts = require(path.join(globalRoot, 'typescript'));
  } catch {
    console.error('TypeScript parser unavailable: run npm install in frontend/ first.');
    process.exit(2);
  }
}
const root = fileURLToPath(new URL('../src/', import.meta.url));
let count = 0;
const errors = [];
function walk(dir) {
  for (const name of fs.readdirSync(dir)) {
    const fn = path.join(dir, name);
    const stat = fs.statSync(fn);
    if (stat.isDirectory()) { walk(fn); continue; }
    if (!/\.(jsx|js)$/.test(fn)) continue;
    const output = ts.transpileModule(fs.readFileSync(fn, 'utf8'), {
      fileName: fn,
      compilerOptions: {jsx: ts.JsxEmit.React, module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020},
      reportDiagnostics: true
    });
    for (const d of output.diagnostics || []) {
      if (d.category === ts.DiagnosticCategory.Error) {
        const pos = d.file && d.start !== undefined ? d.file.getLineAndCharacterOfPosition(d.start) : null;
        errors.push({file: fn, line: pos ? pos.line + 1 : 0, error: ts.flattenDiagnosticMessageText(d.messageText, ' ')});
      }
    }
    count++;
  }
}
walk(root);
console.log(`JSX/JS files checked: ${count}; parse errors: ${errors.length}`);
if (errors.length) { console.error(errors); process.exit(1); }
