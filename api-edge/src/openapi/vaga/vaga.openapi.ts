import { createRoute } from '@hono/zod-openapi';
import { DetalharVagaRequestSchema } from '../../controller/vaga/dto/request/detalhar-vaga.request';
import { ListarVagasRequestSchema } from '../../controller/vaga/dto/request/listar-vagas.request';
import { DetalharVagaResponseSchema } from '../../controller/vaga/dto/response/detalhar-vaga.response';
import { ErroResponseSchema } from '../../controller/vaga/dto/response/erro.response';
import { FiltrosVagasResponseSchema } from '../../controller/vaga/dto/response/filtros-vagas.response';
import { HealthResponseSchema } from '../../controller/vaga/dto/response/health.response';
import { PaginaVagasResponseSchema } from '../../controller/vaga/dto/response/pagina-vagas.response';

export const listarVagasRoute = createRoute({
  method: 'get',
  path: '/vagas',
  tags: ['Vagas'],
  summary: 'Listar vagas paginadas com filtros combinados',
  description:
    'Consulta a base histórica completa de vagas de TI no Cloudflare D1 com busca textual (FTS5), filtros cruzados e paginação server-side.',
  request: {
    query: ListarVagasRequestSchema,
  },
  responses: {
    200: {
      description: 'Página de vagas retornada com sucesso.',
      content: {
        'application/json': {
          schema: PaginaVagasResponseSchema,
        },
      },
    },
    400: {
      description: 'Parâmetros de filtro ou paginação inválidos.',
      content: {
        'application/json': {
          schema: ErroResponseSchema,
        },
      },
    },
  },
});

export const detalharVagaRoute = createRoute({
  method: 'get',
  path: '/vagas/{id}',
  tags: ['Vagas'],
  summary: 'Detalhar uma vaga pelo identificador',
  description: 'Retorna os metadados derivados públicos de uma vaga específica.',
  request: {
    params: DetalharVagaRequestSchema,
  },
  responses: {
    200: {
      description: 'Vaga encontrada.',
      content: {
        'application/json': {
          schema: DetalharVagaResponseSchema,
        },
      },
    },
    400: {
      description: 'Identificador inválido.',
      content: {
        'application/json': {
          schema: ErroResponseSchema,
        },
      },
    },
    404: {
      description: 'Vaga não encontrada.',
      content: {
        'application/json': {
          schema: ErroResponseSchema,
        },
      },
    },
  },
});

export const listarFiltrosRoute = createRoute({
  method: 'get',
  path: '/filtros',
  tags: ['Vagas'],
  summary: 'Listar facetas disponíveis para filtragem',
  description:
    'Retorna os valores distintos e respectivas contagens de vagas para áreas, fontes, modalidades, senioridades, regiões, polos e top 50 tecnologias.',
  responses: {
    200: {
      description: 'Facetas retornadas com sucesso.',
      content: {
        'application/json': {
          schema: FiltrosVagasResponseSchema,
        },
      },
    },
  },
});

export const consultarHealthRoute = createRoute({
  method: 'get',
  path: '/health',
  tags: ['Sistema'],
  summary: 'Verificar saúde da API e frescor do banco D1',
  description:
    'Informa o total de vagas disponíveis no D1, data do último sync incremental e hash opcional do snapshot.',
  responses: {
    200: {
      description: 'API operacional.',
      content: {
        'application/json': {
          schema: HealthResponseSchema,
        },
      },
    },
  },
});
