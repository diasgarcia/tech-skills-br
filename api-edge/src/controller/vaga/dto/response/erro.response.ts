import { z } from '@hono/zod-openapi';

export const ErroResponseSchema = z
  .object({
    status: z.number().int().openapi({ example: 400 }),
    erro: z.string().openapi({ example: 'ERRO_NEGOCIO' }),
    mensagem: z
      .string()
      .openapi({ example: 'A data inicial não pode ser posterior à data final.' }),
    detalhes: z.record(z.string(), z.string()).optional(),
  })
  .openapi('ErroResponse');

export type ErroResponse = z.infer<typeof ErroResponseSchema>;
