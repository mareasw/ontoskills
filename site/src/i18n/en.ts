export default {
  hero: {
    badgeTagline: 'Compiled knowledge for AI agents',
    badgeTerms: ['OWL 2 ontologies', 'Cited claims', 'Rust MCP', 'No model call at query time'],
    headline: 'Knowledge your agent can',
    headlineAccent: 'look up and cite.',
    subheadline: 'Compile skills and documents into validated ontologies and cited claims. Queries are deterministic and call no model.',
    cta: 'Browse OntoStore',
    secondaryCta: 'Get started',
    stats: [
      { value: '0', label: 'API tokens per query' },
      { value: '~7×', label: 'less context at equal accuracy' },
      { value: 'OWL 2', label: 'ontologies + cited claims' },
    ],
    statsNote: 'Measured on 279 documents and 192 questions',
    statsNoteLink: 'how we measured',
  },
  problemSolution: {
    problem: {
      label: 'The problem',
      headline: 'LLMs waste tokens guessing',
      subheadline: 'Every question makes the agent re-read long skill files and documents, which is slow, expensive, and different each run.',
      steps: [
        { name: 'Read', desc: 'parse documents' },
        { name: 'Understand', desc: 'build context' },
        { name: 'Reason', desc: 'infer from text' },
        { name: 'Answer', desc: 'reply' },
      ],
      painPoints: [
        { title: 'Token cost', desc: 'Long documents and skill files fill the context window on every question.', icon: 'warning' },
        { title: 'Inconsistency', desc: 'Same question, different answer. Every single time.', icon: 'shuffle' },
        { title: 'Small models left out', desc: 'Complex skills and long documents overwhelm smaller models.', icon: 'confusion' },
        { title: 'No traceability', desc: 'A generated answer cannot be traced back to a document, a page or a sentence.', icon: 'warning2' },
      ],
    },
    solution: {
      label: 'The solution',
      headline: 'Compile it once, then ask.',
      subheadline: 'Skills compile to OWL 2 ontologies and documents to cited claims. The runtime looks the answer up; nothing is generated at query time.',
      codeExample: {
        agent: '"When must a personal-data breach be notified?"',
        sparql: 'documents_ask(q: "breach notification deadline", budget: 5000)',
        result: 'MT_SCH20-0001 · 48 hours',
        action: 'cited claim · no model call',
      },
      tagline: 'The runtime looks the answer up and returns it with its source.',
    },
  },
  demo: {
    label: 'Try it · no API key',
    title: 'Ask the prebuilt document demo',
    subtitle: 'Six public policy and compliance documents compiled into 528 verified claims. One command, no API key, no model call at query time.',
    commandLabel: 'Ask a question with cited claims',
    command: 'ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb',
    outputTitle: 'TNA_ACCOUNTING · p. 8 · Vouchers',
    outputStatement: 'TNA_ACCOUNTING-0017  Vouchers are claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on.',
    outputQuote: '"Vouchers - claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on"',
    outputNote: 'Real output from examples/demo-kb; no API key, no model call.',
    guide: 'Open the demo guide',
    useCase: 'Policy & compliance use case',
  },
  products: {
    title: 'Products',
    subtitle: 'Three components. One deterministic pipeline.',
    items: [
      {
        name: 'OntoCore',
        description: 'The compiler. Turns SKILL.md and folders of documents into validated OWL 2 ontologies and cited claims.',
        features: ['Skills → OWL 2 ontology', 'Documents → cited claims', 'Deterministic verifier'],
        link: '/docs/ontocore/',
      },
      {
        name: 'OntoStore',
        description: 'The registry. Browse, publish, and discover compiled skills.',
        features: ['Skill discovery', 'Version control', 'CLI integration'],
        link: '/ontostore/',
      },
      {
        name: 'OntoMCP',
        description: 'The runtime. Local MCP server that answers from compiled knowledge, with no model call at query time.',
        features: ['skill + three document tools', 'SPARQL over an in-memory graph', 'Rust, no network at query time'],
        link: '/docs/mcp/',
      },
    ],
  },
  roadmap: {
    title: 'Where the project stands',
    subtitle: 'Shipped, measured, in progress, planned',
    groups: [
      {
        tone: 'shipped',
        label: 'Shipped',
        items: [
          'OntoCore: SKILL.md → OWL 2 ontology; document folders → cited claims',
          'OntoMCP: four tools, skill, documents_ask, documents_claim and documents_query',
          'OntoStore: versioned compiled skills',
        ],
      },
      {
        tone: 'measured',
        label: 'Measured',
        items: [
          'Document layer vs GraphRAG, Nano-GraphRAG, RAPTOR and a BM25 floor, on 279 documents and 192 questions',
          'Demo corpus: 5 680 claims, 99.8 % ok at the verifier, $1.27',
        ],
      },
      {
        tone: 'progress',
        label: 'In progress',
        items: [
          'Document retrieval on the 20-question demo set: 16/20 hits, recall 0.658; the hit bar is 18/20',
          'OntoStore: versioning, team collaboration, community contributions',
        ],
      },
      {
        tone: 'planned',
        label: 'Planned',
        items: [
          'OntoClaw, an agent built on the compiled knowledge',
        ],
      },
    ],
  },
  cta: {
    headline: 'Ready to make your agent deterministic?',
    command: 'npx ontoskills install mcp',
    installMCP: 'Install OntoMCP',
    primaryButton: 'Get started',
    secondaryButton: 'Browse OntoStore',
  },
  header: {
    ontostore: 'OntoStore',
    howItWorks: 'How it works',
    benchmark: 'Benchmark',
    docs: 'Docs',
    getStarted: 'Get started',
  },
  footer: {
    product: 'Product',
    resources: 'Resources',
    community: 'Community',
    roadmap: 'Roadmap',
    documentation: 'Documentation',
    documents: 'Document knowledge base',
    gettingStarted: 'Getting started',
    cliReference: 'CLI reference',
    architecture: 'Architecture',
    copyright: '© 2026 OntoSkills. All rights reserved.',
  },
  howItWorks: {
    title: 'How it works',
    subtitle: 'Two sources, one compiler, one deterministic runtime',
    steps: [
      {
        title: '1. Sources',
        description: 'Author a skill as SKILL.md, or point OntoCore at a folder of documents (PDF, Word, HTML, Markdown or plain text).',
        code: '# a skill\nskills/my-skill/SKILL.md\n\n# or a folder of documents\ndocuments/*.pdf',
      },
      {
        title: '2. Compile',
        description: 'OntoCore compiles skills into an OWL 2 ontology and documents into atomic claims, each with a verbatim quote and a locator.',
        code: '# skills → ontology\nontocore compile\n\n# documents → cited claims\nontocore ingest ./documents -o kb',
      },
      {
        title: '3. Query',
        description: 'OntoMCP answers over the compiled artifacts: one skill tool and three read-only document tools. No model is called.',
        code: 'skill(q: "create a pdf")\n\ndocuments_ask(q: "breach notification deadline",\n              budget: 5000)',
      },
      {
        title: '4. Answer',
        description: 'The caller gets typed knowledge or cited claims: a document, a page, a quote. Nothing is generated at query time.',
        code: '// documents_ask result\n{\n  "claim_id": "MT_SCH20-0001",\n  "quote": "…within 48 hours…",\n  "locator": { "page": 4 }\n}',
      },
    ],
    cta: {
      headline: 'Ready to compile your knowledge?',
      button: 'Read the docs',
    },
  },
  ontostore: {
    title: 'OntoStore: browse ontological skills',
    headline: 'Browse ontological skills. Copy install commands.',
    subtitle: 'Find skills by intent, name, or description. Copy install commands directly.',
    storeLabel: 'Store',
  },
} as const;
