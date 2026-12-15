const test = require("node:test");
const assert = require("node:assert/strict");
const { buildOntocoreWrapperScript } = require("../lib/install.js");

test("ontocore wrapper points at the managed ontology and skills roots", () => {
  const script = buildOntocoreWrapperScript({
    homeRoot: "/tmp/onto-home",
    skillsDir: "/tmp/onto-home/skills",
    venvDir: "/tmp/onto-home/core/venv",
  });

  assert.match(script, /ONTOSKILLS_ONTOLOGY_ROOT="\/tmp\/onto-home\/ontologies"/);
  assert.match(script, /ONTOSKILLS_SKILLS_DIR="\/tmp\/onto-home\/skills"/);
  assert.match(script, /exec "\/tmp\/onto-home\/core\/venv\/bin\/ontocore" "\$@"/);
});
