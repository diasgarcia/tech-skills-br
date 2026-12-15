import { safeApiRelativeHref } from './safe-api-href';

describe('safeApiRelativeHref', () => {
  it('aceita apenas caminhos relativos da API estática', () => {
    expect(safeApiRelativeHref('/api/areas/backend.json')).toBe('api/areas/backend.json');
    expect(safeApiRelativeHref('api/areas/backend.json')).toBe('api/areas/backend.json');
    expect(safeApiRelativeHref('api/senioridades/nao-informado.json')).toBe(
      'api/senioridades/nao-informado.json',
    );
  });

  it('rejeita URLs externas, travessia e formatos inesperados', () => {
    for (const endpoint of [
      'https://example.test/api/areas/backend.json',
      'api/../areas.json',
      'api/areas/Backend.JSON',
      'api/areas/backend.json?x=1',
      'javascript:alert(1)',
      '',
      null,
      undefined,
    ]) {
      expect(safeApiRelativeHref(endpoint)).toBeNull();
    }
  });
});
