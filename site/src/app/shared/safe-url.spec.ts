import { safeExternalUrl } from './safe-url';

describe('safeExternalUrl', () => {
  it('rejeita URLs que não são HTTP(S) absolutas', () => {
    for (const url of [
      'javascript:alert(1)',
      'data:text/html,test',
      '//example.test',
      '/vaga',
      'https://',
      'file:///tmp/test',
      'java\nscript:alert(1)',
      '',
      null,
      undefined,
      123,
    ]) {
      expect(safeExternalUrl(url)).toBeNull();
    }
  });

  it('normaliza URLs HTTP(S) com espaços e maiúsculas', () => {
    expect(safeExternalUrl(' HTTPS://example.test/vaga ')).toBe('https://example.test/vaga');
    expect(safeExternalUrl('http://example.test/vaga?a=1')).toBe('http://example.test/vaga?a=1');
  });
});
