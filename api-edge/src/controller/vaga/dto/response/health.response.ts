import { z } from '@hono/zod-openapi';

export const HealthResponseSchema = z
  .object({
    status: z.literal('ok').openapi({ example: 'ok' }),
    total_vagas: z.number().int().min(0).openapi({ example: 14901 }),
    ultimo_sync: z.string().nullable().openapi({ example: '2026-12-26T18:59:14Z' }),
    snapshot_sha256: z.string().nullable().openapi({ example: null }),
  })
  .openapi('HealthResponse');

export type HealthResponse = z.infer<typeof HealthResponseSchema>;
