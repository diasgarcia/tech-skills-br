import { z } from '@hono/zod-openapi';
import { ListarVagaResponseSchema } from './listar-vaga.response';

export const PaginacaoResponseSchema = z
  .object({
    pagina: z.number().int().min(1).openapi({ example: 1 }),
    limite: z.number().int().min(1).max(100).openapi({ example: 20 }),
    total: z.number().int().min(0).openapi({ example: 14901 }),
    total_paginas: z.number().int().min(0).openapi({ example: 746 }),
    tem_proxima: z.boolean().openapi({ example: true }),
  })
  .openapi('PaginacaoResponse');

export const PaginaVagasResponseSchema = z
  .object({
    dados: z.array(ListarVagaResponseSchema),
    paginacao: PaginacaoResponseSchema,
  })
  .openapi('PaginaVagasResponse');

export type PaginacaoResponse = z.infer<typeof PaginacaoResponseSchema>;
export type PaginaVagasResponse = z.infer<typeof PaginaVagasResponseSchema>;
