import { TestBed } from '@angular/core/testing';
import { ApiDocs } from './api-docs';

describe('ApiDocs', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [ApiDocs] }).compileComponents();
  });

  it('lista os endpoints públicos com links seguros e comando de terminal', () => {
    const fixture = TestBed.createComponent(ApiDocs);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const rows = Array.from(element.querySelectorAll('.api-table .mat-mdc-row'));
    const links = Array.from(element.querySelectorAll<HTMLAnchorElement>('.api-table a'));

    expect(rows).toHaveLength(9);
    expect(rows[0].textContent).toContain('GET /api/resumo.json');
    expect(rows[0].textContent).toContain('Metadados gerais');
    expect(links).toHaveLength(9);
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      'api/resumo.json',
      'api/areas.json',
      'api/tecnologias.json',
      'api/vagas.json',
      'api/vagas-recentes.json',
      'api/fontes/index.json',
      'api/areas/index.json',
      'api/modalidades/index.json',
      'api/senioridades/index.json',
    ]);
    for (const link of links) {
      expect(link.getAttribute('target')).toBe('_blank');
      expect(link.getAttribute('rel')).toBe('noopener noreferrer');
      expect(link.getAttribute('title')).toBe('Abrir JSON');
    }
    expect(element.textContent).toContain('/api/fontes/{slug}.json');
    expect(element.querySelector('pre code')?.textContent).toBe(
      'curl -s https://diasgarcia.github.io/tech-skills-br/api/modalidades/remoto.json | jq .[0:5]',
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
      new URL('api/resumo.json', window.location.href).toString(),
    );
    expect(endpointCopyBtn.textContent?.trim()).toBe('Copiado');

    curlCopyBtn.click();
    await Promise.resolve();
    fixture.detectChanges();
    expect(writeText).toHaveBeenCalledWith(
      'curl -s https://diasgarcia.github.io/tech-skills-br/api/modalidades/remoto.json | jq .[0:5]',
    );
    expect(curlCopyBtn.textContent?.trim()).toBe('Copiado');
  });
});
