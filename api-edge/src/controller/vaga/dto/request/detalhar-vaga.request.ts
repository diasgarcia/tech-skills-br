import { z } from '@hono/zod-openapi';

export const DetalharVagaRequestSchema = z.object({
  id: z.coerce
    .number()
    .int('O identificador da vaga deve ser um número inteiro.')
    .positive('O identificador da vaga deve ser positivo.')
    .openapi({
      param: { name: 'id', in: 'path' },
      description: 'Identificador numérico único da vaga.',
      example: 42,
    }),
});

export type DetalharVagaRequest = z.infer<typeof DetalharVagaRequestSchema>;
