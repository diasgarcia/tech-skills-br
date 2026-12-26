import { z } from '@hono/zod-openapi';

const campoTextoOpcional = z
  .string()
  .trim()
  .transform((valor) => (valor === '' ? undefined : valor))
  .optional();

export const ListarVagasRequestSchema = z.object({
  q: campoTextoOpcional.openapi({
    description: 'Busca textual (FTS5) em título, empresa, localidade e tecnologias.',
    example: 'python remoto',
  }),
  skill: campoTextoOpcional.openapi({
    description: 'Filtra por tecnologia/skill (nome ou slug).',
    example: 'python',
  }),
  area: campoTextoOpcional.openapi({
    description: 'Filtra por área de atuação (nome ou slug).',
    example: 'backend',
  }),
  modalidade: campoTextoOpcional.openapi({
    description: 'Filtra por modalidade de trabalho (Remoto, Híbrido, Presencial ou slug).',
    example: 'remoto',
  }),
  senioridade: campoTextoOpcional.openapi({
    description: 'Filtra por senioridade (Estágio, Júnior, Pleno, Sênior ou slug).',
    example: 'junior',
  }),
  fonte: campoTextoOpcional.openapi({
    description: 'Filtra pela plataforma de origem (linkedin, gupy, infojobs, trampos).',
    example: 'gupy',
  }),
  regiao: campoTextoOpcional.openapi({
    description: 'Filtra pela macrorregião geográfica (ex.: Sudeste, Sul).',
    example: 'Sudeste',
  }),
  polo: campoTextoOpcional.openapi({
    description: 'Filtra pelo polo tecnológico/cidade principal.',
    example: 'São Paulo',
  }),
  de: campoTextoOpcional.openapi({
    description: 'Data mínima de publicação no formato YYYY-MM-DD.',
    example: '2026-10-01',
  }),
  ate: campoTextoOpcional.openapi({
    description: 'Data máxima de publicação no formato YYYY-MM-DD.',
    example: '2026-12-31',
  }),
  page: z.coerce
    .number()
    .int('O parâmetro page deve ser um número inteiro.')
    .min(1, 'O parâmetro page deve ser no mínimo 1.')
    .default(1)
    .openapi({
      description: 'Número da página (começa em 1).',
      example: 1,
    }),
  limit: z.coerce
    .number()
    .int('O parâmetro limit deve ser um número inteiro.')
    .min(1, 'O parâmetro limit deve ser no mínimo 1.')
    .max(100, 'O parâmetro limit deve ser no máximo 100.')
    .default(20)
    .openapi({
      description: 'Quantidade de registros por página (1 a 100).',
      example: 20,
    }),
});

export type ListarVagasRequest = z.infer<typeof ListarVagasRequestSchema>;
