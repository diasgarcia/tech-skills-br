import { z } from '@hono/zod-openapi';

export const ListarVagaResponseSchema = z
  .object({
    id: z.number().int().openapi({ example: 42 }),
    titulo: z.string().openapi({ example: 'Desenvolvedor(a) Backend Python Júnior' }),
    empresa: z.string().openapi({ example: 'Acme Tech' }),
    area: z.string().openapi({ example: 'Backend' }),
    senioridade: z.string().openapi({ example: 'Júnior' }),
    localidade: z.string().openapi({ example: 'São Paulo, SP' }),
    polo: z.string().openapi({ example: 'São Paulo' }),
    regiao: z.string().openapi({ example: 'Sudeste' }),
    modalidade: z.string().openapi({ example: 'Remoto' }),
    modalidade_declarada: z.boolean().openapi({ example: true }),
    data_publicacao: z.string().openapi({ example: '20/12/2026' }),
    fonte: z.string().openapi({ example: 'gupy' }),
    url: z.string().openapi({ example: 'https://empresa.gupy.io/jobs/42' }),
    tecnologias: z.array(z.string()).openapi({ example: ['Python', 'SQL', 'Docker'] }),
  })
  .openapi('ListarVagaResponse');

export type ListarVagaResponse = z.infer<typeof ListarVagaResponseSchema>;
