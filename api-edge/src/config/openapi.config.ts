export const OPENAPI_CONFIG = {
  openapi: '3.1.0',
  info: {
    title: 'Tech Skills Brasil — API v2',
    version: '2.0.0',
    description:
      'API pública somente leitura de vagas de tecnologia no Brasil com busca textual (FTS5), paginação server-side e filtros combinados sobre Cloudflare D1. Expõe exclusivamente as 15 colunas derivadas públicas (sem o texto bruto das descrições).',
    license: {
      name: 'MIT',
      url: 'https://github.com/diasgarcia/tech-skills-br/blob/main/LICENSE',
    },
  },
  servers: [
    {
      url: 'https://techskillsbr.diasgarcia.com',
      description: 'Produção (Cloudflare Pages + D1)',
    },
  ],
  tags: [
    {
      name: 'Vagas',
      description: 'Consulta paginada, detalhamento e facetas das vagas de TI coletadas no Brasil.',
    },
    {
      name: 'Sistema',
      description: 'Metadados de saúde e sincronização do banco D1.',
    },
  ],
};
