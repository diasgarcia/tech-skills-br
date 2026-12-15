# Painel Tech Skills Brasil

Aplicação Angular (standalone, signals, `OnPush` e Angular Material) que exibe os dados
estáticos gerados em `site/public/api/`. O build de produção é copiado para `_site/` por
`scripts/build_pages.py` e publicado no GitHub Pages.

## Requisitos

- Node 24 LTS (versão definida em `.nvmrc`)
- npm

## Comandos

```bash
npm ci
npm start                 # servidor de desenvolvimento em http://localhost:4200/
npm run build -- --base-href /tech-skills-br/
npm test -- --watch=false
npm run lint
npm run format:check
```

Os dados locais do painel vêm de `public/api/` (gerada por `python scripts/export_pages_data.py`;
pasta ignorada pelo Git). Sem ela, o painel exibe o erro de carregamento com botão de nova
tentativa.

## Estrutura

```text
src/
├── index.html  main.ts  styles.css  material-theme.scss  test-setup.ts
└── app/
    ├── app.ts / app.html / app.config.ts
    ├── core/        config, API (HttpClient) e Analytics/LGPD
    ├── shared/      safe-url, search-text e UI (bar, badge, card, scroll-table)
    ├── layout/      tabs-nav e footer
    └── features/    resumo, skills, areas, vagas, api-docs, sobre, privacy
```

Cada componente fica na própria pasta com template, estilos e testes. As abas são estado em
signal (sem Router); cada feature é carregada com `@defer`. O explorador de vagas usa
`VagasStore` (`providedIn: 'root'`) para cache, busca E-lógica/prefixo/sem acento e lotes de 50;
os detalhes usam CDK Overlay no hover e `MatDialog` no modal.
