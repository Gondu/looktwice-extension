import { runAll } from './harness.js';
import './hostname.test.js';
import './listparse.test.js';
import './rules.test.js';
import './messages.test.js';
import './address.test.js';
import './score.test.js';
import './rdap.test.js';

const results = await runAll();
window.__results = results;
document.getElementById('out').textContent = results.map((r) => `${r.ok ? 'PASS' : 'FAIL'} ${r.name}${r.ok ? '' : `\n  ${r.error}`}`).join('\n');
