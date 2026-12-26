import { z } from '@hono/zod-openapi';
import { ListarVagaResponseSchema } from './listar-vaga.response';

export const DetalharVagaResponseSchema = ListarVagaResponseSchema.extend({
  area_slug: z.string().openapi({ example: 'backend' }),
  senioridade_slug: z.string().openapi({ example: 'junior' }),
  modalidade_slug: z.string().openapi({ example: 'remoto' }),
  atualizado_em: z.string().openapi({ example: '2026-12-26 12:00:00' }),
}).openapi('DetalharVagaResponse');

export type DetalharVagaResponse = z.infer<typeof DetalharVagaResponseSchema>;
