/** Aceita apenas caminhos relativos conhecidos da API estática ou da API v2. */
export function safeApiRelativeHref(endpoint: unknown): string | null {
  const value = String(endpoint || '')
    .trim()
    .replace(/^\/+/, '');
  if (/^api\/[a-z0-9/_-]+\.json$/.test(value)) {
    return value;
  }
  if (/^api\/v2\/vagas\?(area|fonte|modalidade|senioridade|skill)=[a-z0-9-]+$/.test(value)) {
    return value;
  }
  return null;
}
