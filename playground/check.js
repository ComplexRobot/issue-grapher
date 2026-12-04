const fs = require('fs');
// Run by check.py: the temp folder it made (cases, limits, xcases, js/ from --emit-js), then the mode.
const dir = process.argv[2] + '/';
const make = require(dir + 'js/generator.js');
const spec = JSON.parse(fs.readFileSync(dir + 'js/spec.json', 'utf8'));
const G = make(spec);
// No mode: cases.json on the page sample, then the size-guard cases. `x`: xcases.json, the
// cross-repo cases on their own sample. Any other mode: cases.json on that sample file.
const mode = process.argv[3];
const cross = mode === 'x' ? JSON.parse(fs.readFileSync(dir + 'xcases.json', 'utf8')) : null;
const sample = cross ? cross.sample : JSON.parse(fs.readFileSync(mode || dir + 'js/sample.json', 'utf8'));
const cases = cross ? cross.cases : JSON.parse(fs.readFileSync(dir + 'cases.json', 'utf8'));
const out = cases.map((c) => G.run(c, sample));
if (!mode) {
  // Size-guard cases: the same lowered limits and sample as check.py gives render.py.
  const limits = JSON.parse(fs.readFileSync(dir + 'limits.json', 'utf8'));
  for (const c of limits.cases) {
    const L = make({ ...spec, maxEdges: c.maxEdges, maxDiagram: c.maxDiagram });
    out.push(L.run(c.raw, limits.samples[c.sample]));
  }
}
process.stdout.write(JSON.stringify(out));
