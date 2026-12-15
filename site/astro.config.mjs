import { defineConfig } from 'astro/config';
import tailwind from '@astrojs/tailwind';
import starlight from '@astrojs/starlight';
import sitemap from '@astrojs/sitemap';
import mermaid from 'astro-mermaid';
import react from '@astrojs/react';

export default defineConfig({
  prefetch: {
    prefetchAll: false,
    defaultStrategy: 'hover'
  },
  integrations: [
    react(),
    sitemap(),
    mermaid({
      theme: 'dark'
    }),
    starlight({
      title: 'OntoSkills',
      description: 'Compile skills and documents into validated ontologies and cited claims, and query them deterministically through a local Rust MCP runtime.',
      logo: {
        src: './src/assets/ontoskills-logo.png',
        replacesTitle: false,
      },
      favicon: '/ontoskills-logo.png',
      disable404Route: true,
      customCss: ['./src/styles/starlight.css'],
      sidebar: [
        {
          label: 'Documentation',
          translations: { 'zh-CN': '文档' },
          autogenerate: { directory: 'docs' },
        },
      ],
      head: [
        {
          tag: 'meta',
          attrs: { property: 'og:image', content: 'https://ontoskills.sh/og-image.png' }
        },
        {
          tag: 'meta',
          attrs: { name: 'twitter:image', content: 'https://ontoskills.sh/og-image.png' }
        }
      ],
      components: {
        Head: './src/components/Head.astro',
        PageTitle: './src/components/CustomPageTitle.astro',
      },
      defaultLocale: 'root',
      locales: {
        root: {
          label: 'English',
          lang: 'en',
        },
        zh: {
          label: '中文',
          lang: 'zh-CN',
        },
      },
    }),
    tailwind(),
  ],
  output: 'static',
  site: 'https://ontoskills.sh',
});
