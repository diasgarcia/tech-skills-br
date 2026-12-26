export class NegocioError extends Error {
  public readonly statusCode = 400 as const;
  public readonly codigo = 'ERRO_NEGOCIO' as const;

  constructor(
    message: string,
    public readonly detalhes?: Record<string, string>,
  ) {
    super(message);
    this.name = 'NegocioError';
  }
}
