export default {
  hero: {
    badgeTagline: '为 AI 智能体编译知识',
    badgeTerms: ['OWL 2 本体', '带引用的声明', 'Rust MCP', '查询时不调用模型'],
    headline: '查得到，',
    headlineAccent: '不用猜。',
    subheadline: '将技能和文档编译为经过验证的本体与带引用的声明，以确定性方式查询，查询时不调用模型。',
    cta: '浏览 OntoStore',
    secondaryCta: '开始使用',
    stats: [
      { value: '0', label: '每次查询的 API 令牌' },
      { value: '~7×', label: '同等准确率下更少的上下文' },
      { value: 'OWL 2', label: '本体 + 带引用的声明' },
    ],
    statsNote: '在 279 个文档和 192 个问题上测量',
    statsNoteLink: '测量方法',
  },
  problemSolution: {
    problem: {
      label: '问题',
      headline: '每个问题都要重新读一遍',
      subheadline: '每个问题都让智能体重新阅读冗长的技能文件和文档，进程缓慢、成本高，而且每次结果都不同。',
      steps: [
        { name: '阅读', desc: '解析文档' },
        { name: '理解', desc: '构建上下文' },
        { name: '推理', desc: '从文本推断' },
        { name: '回答', desc: '回复' },
      ],
      painPoints: [
        { title: '令牌成本', desc: '每个问题都要把冗长的文档和技能文件塞进上下文窗口。', icon: 'warning' },
        { title: '不一致', desc: '相同的问题，不同的答案。每次都是如此。', icon: 'shuffle' },
        { title: '小模型被挡在门外', desc: '复杂的技能和长文档会让较小的模型不堪重负。', icon: 'confusion' },
        { title: '无法追溯', desc: '生成的答案无法追溯到某份文档、某一页或某一句。', icon: 'warning2' },
      ],
    },
    solution: {
      label: '解决方案',
      headline: '编译一次，然后提问。',
      subheadline: '技能编译为 OWL 2 本体，文档编译为带引用的声明。答案由运行时查出，查询时不生成任何内容。',
      codeExample: {
        agent: '“个人数据泄露必须在多长时间内通知？”',
        sparql: 'documents_ask(q: "breach notification deadline", budget: 5000)',
        result: 'MT_SCH20-0001 · 48 小时',
        action: '带引用的声明 · 不调用模型',
      },
      tagline: '运行时查出答案，并连同出处一起返回。',
    },
  },
  demo: {
    label: '立即试用 · 无需 API key',
    title: '向预构建的文档演示提问',
    subtitle: '六份公开的政策与合规文档，编译为 528 条通过校验的声明。一条命令，无需 API key，查询时不调用模型。',
    commandLabel: '带引用地回答一个问题',
    command: 'ontocore ask "What counts as a voucher in accounting records?" --kb examples/demo-kb',
    outputTitle: 'TNA_ACCOUNTING · 第 8 页 · Vouchers',
    outputStatement: 'TNA_ACCOUNTING-0017  Vouchers are claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on.',
    outputQuote: '"Vouchers - claims for payment, purchase orders, requisition for goods and services, accounts payable, invoices and so on"',
    outputNote: '来自 examples/demo-kb 的真实输出；无需 API key，不调用模型。',
    guide: '打开演示指南',
    useCase: '政策与合规用例',
  },
  products: {
    title: '产品',
    subtitle: '三个组件。一个确定性管道。',
    items: [
      {
        name: 'OntoCore',
        description: '编译器。将 SKILL.md 和文档目录转换为经过验证的 OWL 2 本体与带引用的声明。',
        features: ['技能 → OWL 2 本体', '文档 → 带引用的声明', '确定性校验器'],
        link: '/zh/docs/ontocore/',
      },
      {
        name: 'OntoStore',
        description: '注册表。浏览、发布和发现已编译的技能。',
        features: ['技能发现', '版本控制', 'CLI 集成'],
        link: '/zh/ontostore/',
      },
      {
        name: 'OntoMCP',
        description: '运行时。本地 MCP 服务器，基于已编译的知识作答，查询时不调用模型。',
        features: ['skill + 三个文档工具', '内存图上的 SPARQL 查询', 'Rust 实现，查询时不联网'],
        link: '/zh/docs/mcp/',
      },
    ],
  },
  roadmap: {
    title: '项目现状',
    subtitle: '已交付、已测量、进行中、计划中',
    groups: [
      {
        tone: 'shipped',
        label: '已交付',
        items: [
          'OntoCore：SKILL.md → OWL 2 本体；文档目录 → 带引用的声明',
          'OntoMCP：四个工具：skill、documents_ask、documents_claim 和 documents_query',
          'OntoStore：带版本的已编译技能',
        ],
      },
      {
        tone: 'measured',
        label: '已测量',
        items: [
          '文档层对比 GraphRAG、Nano-GraphRAG、RAPTOR 与 BM25 floor，在 279 个文档和 192 个问题上',
          '演示语料：5 680 条声明，校验器 99.8 % ok，花费 $1.27',
        ],
      },
      {
        tone: 'progress',
        label: '进行中',
        items: [
          '20 个问题演示集上的文档检索：命中 16/20，召回 0.658；命中门槛为 18/20',
          'OntoStore：版本管理、团队协作、社区贡献',
        ],
      },
      {
        tone: 'planned',
        label: '计划中',
        items: [
          'OntoClaw：基于编译知识的智能体',
        ],
      },
    ],
  },
  cta: {
    headline: '准备好让你的代理变得确定性了吗？',
    command: 'npx ontoskills install mcp',
    installMCP: '安装 OntoMCP',
    primaryButton: '开始使用',
    secondaryButton: '浏览 OntoStore',
  },
  header: {
    ontostore: 'OntoStore',
    howItWorks: '工作原理',
    benchmark: '基准测试',
    docs: '文档',
    getStarted: '开始使用',
  },
  footer: {
    product: '产品',
    resources: '资源',
    community: '社区',
    roadmap: '路线图',
    documentation: '文档',
    documents: '文档知识库',
    gettingStarted: '开始使用',
    cliReference: 'CLI 参考',
    architecture: '架构',
    copyright: '© 2026 OntoSkills. 保留所有权利。',
  },
  howItWorks: {
    title: '工作原理',
    subtitle: '两个来源，一个编译器，一个确定性运行时',
    steps: [
      {
        title: '1. 来源',
        description: '把技能写成 SKILL.md，或让 OntoCore 读取一个文档目录（PDF、Word、HTML、Markdown 或纯文本）。',
        code: '# 一个技能\nskills/my-skill/SKILL.md\n\n# 或者一个文档目录\ndocuments/*.pdf',
      },
      {
        title: '2. 编译',
        description: 'OntoCore 把技能编译为 OWL 2 本体，把文档编译为原子声明，每条声明都带逐字引文和定位信息。',
        code: '# 技能 → 本体\nontocore compile\n\n# 文档 → 带引用的声明\nontocore ingest ./documents -o kb',
      },
      {
        title: '3. 查询',
        description: 'OntoMCP 在编译产物上作答：一个技能工具和三个只读文档工具。不调用模型。',
        code: 'skill(q: "create a pdf")\n\ndocuments_ask(q: "breach notification deadline",\n              budget: 5000)',
      },
      {
        title: '4. 回答',
        description: '调用方得到类型化知识或带引用的声明：文档、页码、引文。查询时不生成任何内容。',
        code: '// documents_ask 返回\n{\n  "claim_id": "MT_SCH20-0001",\n  "quote": "…48 小时内…",\n  "locator": { "page": 4 }\n}',
      },
    ],
    cta: {
      headline: '准备好编译你的知识了吗？',
      button: '阅读文档',
    },
  },
  ontostore: {
    title: 'OntoStore：浏览本体技能',
    headline: '浏览本体技能。复制安装命令。',
    subtitle: '通过意图、名称或描述查找技能。直接复制安装命令。',
    storeLabel: '商店',
  },
} as const;
