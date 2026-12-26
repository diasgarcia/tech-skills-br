export class RecursoNaoEncontradoError extends Error {
  public readonly statusCode = 404 as const;
  public readonly codigo = 'RECURSO_NAO_ENCONTRADO' as const;

  constructor(message: string) {
    super(message);
    this.name = 'RecursoNaoEncontradoError';
  }
}
