import { TestBed } from '@angular/core/testing';
import { ApiDocs } from './api-docs';

describe('ApiDocs', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [ApiDocs] }).compileComponents();
  });

  it('lista os endpoints da API v2 e JSONs estáticos com Swagger UI e comando curl', () => {
    const fixture = TestBed.createComponent(ApiDocs);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const rows = Array.from(element.querySelectorAll('.api-table .mat-mdc-row'));
    const links = Array.from(element.querySelectorAll<HTMLAnchorElement>('.api-table a'));

    expect(rows).toHaveLength(9);
    expect(rows[0].textContent).toContain('GET /api/v2/vagas');
    expect(rows[0].textContent).toContain('FTS5');
    expect(links).toHaveLength(9);
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      'api/v2/vagas',
      'api/v2/docs',
      'api/v2/filtros',
      'api/v2/health',
      'api/v2/openapi.json',
      'api/resumo.json',
      'api/areas.json',
      'api/tecnologias.json',
      'api/vagas-recentes.json',
    ]);
    for (const link of links) {
      expect(link.getAttribute('target')).toBe('_blank');
      expect(link.getAttribute('rel')).toBe('noopener noreferrer');
      expect(link.getAttribute('title')).toBe('Abrir endpoint');
    }
    const swaggerLink = element.querySelector<HTMLAnchorElement>('.hint a');
    expect(swaggerLink?.getAttribute('href')).toBe('api/v2/docs');
    expect(element.querySelector('pre code')?.textContent).toBe(
      'curl -s "https://techskillsbr.diasgarcia.com/api/v2/vagas?skill=python&modalidade=remoto&limit=5" | jq .dados',
    );
  });

  it('copia a URL de um endpoint e o comando curl para a área de transferência', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    });

    const fixture = TestBed.createComponent(ApiDocs);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const endpointCopyBtn = element.querySelector<HTMLButtonElement>('.api-table .copy-btn')!;
    const curlCopyBtn = element.querySelector<HTMLButtonElement>('.terminal-head .copy-btn')!;

    endpointCopyBtn.click();
    await Promise.resolve();
    fixture.detectChanges();
    expect(writeText).toHaveBeenCalledWith(
      new URL('api/v2/vagas', window.location.href).toString(),
    );
    expect(endpointCopyBtn.textContent?.trim()).toBe('Copiado');

    curlCopyBtn.click();
    await Promise.resolve();
    fixture.detectChanges();
    expect(writeText).toHaveBeenCalledWith(
      'curl -s "https://techskillsbr.diasgarcia.com/api/v2/vagas?skill=python&modalidade=remoto&limit=5" | jq .dados',
    );
    expect(curlCopyBtn.textContent?.trim()).toBe('Copiado');
  });
});
