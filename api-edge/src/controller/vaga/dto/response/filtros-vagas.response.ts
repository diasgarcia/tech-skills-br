import { z } from '@hono/zod-openapi';

export const OpcaoFiltroResponseSchema = z
  .object({
    valor: z.string().openapi({ example: 'Backend' }),
    slug: z.string().optional().openapi({ example: 'backend' }),
    vagas: z.number().int().min(0).openapi({ example: 2340 }),
  })
  .openapi('OpcaoFiltroResponse');

export const FiltrosVagasResponseSchema = z
  .object({
    areas: z.array(OpcaoFiltroResponseSchema),
    fontes: z.array(OpcaoFiltroResponseSchema),
    modalidades: z.array(OpcaoFiltroResponseSchema),
    senioridades: z.array(OpcaoFiltroResponseSchema),
    regioes: z.array(OpcaoFiltroResponseSchema),
    polos: z.array(OpcaoFiltroResponseSchema),
    top_skills: z.array(OpcaoFiltroResponseSchema),
  })
  .openapi('FiltrosVagasResponse');

export type FiltrosVagasResponse = z.infer<typeof FiltrosVagasResponseSchema>;
