/** Aceita apenas caminhos relativos conhecidos da API estática. */
export function safeApiRelativeHref(endpoint: unknown): string | null {
  const value = String(endpoint || '')
    .trim()
    .replace(/^\/+/, '');
  return /^api\/[a-z0-9/_-]+\.json$/.test(value) ? value : null;
}
