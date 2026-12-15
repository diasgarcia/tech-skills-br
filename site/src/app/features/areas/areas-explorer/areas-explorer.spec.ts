import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ApiService } from '../../../core/api/api.service';
import { makeArea, makeAreaSkills, makeResumo } from '../../../testing/fixtures';
import { AreasExplorer } from './areas-explorer';

describe('AreasExplorer', () => {
  let api: ApiService;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AreasExplorer],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    api = TestBed.inject(ApiService);
  });

  afterEach(() => {
    document.querySelectorAll('.cdk-overlay-container').forEach((node) => node.remove());
  });

  function setup() {
    api.areas.set([
      makeArea({ area: 'Backend', vagas: 10, percentual: 50, endpoint: '/api/areas/backend.json' }),
      makeArea({
        area: 'Frontend',
        vagas: 5,
        percentual: 25,
        endpoint: '/api/areas/frontend.json',
      }),
    ]);
    api.resumo.set(
      makeResumo({
        skills_by_area: {
          Backend: makeAreaSkills({
            total_vagas: 10,
            vagas_com_tech: 8,
            skills: [
              { nome: 'Python', grupo: 'linguagens', vagas: 6, percentual: 75 },
              { nome: 'SQL', grupo: 'bancos', vagas: 4, percentual: 50 },
            ],
          }),
          Frontend: makeAreaSkills({
            total_vagas: 5,
            vagas_com_tech: 4,
            skills: [{ nome: 'JavaScript', grupo: 'linguagens', vagas: 3, percentual: 75 }],
          }),
        },
      }),
    );
    const fixture = TestBed.createComponent(AreasExplorer);
    fixture.detectChanges();
    return fixture;
  }

  it('seleciona a primeira área e exibe subtítulo, link JSON e habilidades', async () => {
    const fixture = setup();
    await fixture.whenStable();
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const select = element.querySelector<HTMLElement>('mat-select');
    const subtitle = element.querySelector('#area-detail-subtitle');
    const link = subtitle?.querySelector<HTMLAnchorElement>('a');
    const rows = Array.from(element.querySelectorAll('.skills-table .mat-mdc-row'));

    expect(select?.textContent).toContain('Backend');
    expect(select?.textContent).toContain('(10)');
    expect(element.querySelector('.areas-label')?.textContent?.trim()).toBe(
      'Habilidades mais citadas em',
    );
    expect(subtitle?.textContent).toContain(
      '10 anúncios na área. Frequência calculada sobre 8 com ao menos uma habilidade identificada.',
    );
    expect(link?.getAttribute('href')).toBe('api/areas/backend.json');
    expect(link?.getAttribute('target')).toBe('_blank');
    expect(link?.getAttribute('rel')).toBe('noopener noreferrer');
    expect(link?.textContent).toBe('JSON da área ↗');
    expect(rows).toHaveLength(2);
    expect(rows[0].textContent).toContain('1');
    expect(rows[0].textContent).toContain('Python');
    expect(rows[0].textContent).toContain('75%');
    expect((rows[0].querySelector('.bar-fill') as HTMLElement).style.background).toContain(
      'var(--purple)',
    );
  });

  it('troca de área ao selecionar outra especialidade no menu', async () => {
    const fixture = setup();
    const element = fixture.nativeElement as HTMLElement;
    const trigger = element.querySelector<HTMLElement>('.mat-mdc-select-trigger');

    trigger?.click();
    fixture.detectChanges();
    await fixture.whenStable();

    const options = Array.from(document.querySelectorAll<HTMLElement>('mat-option'));
    expect(options).toHaveLength(2);
    expect(options[1].querySelector('.area-option-name')?.textContent?.trim()).toBe('Frontend');
    expect(options[1].querySelector('.area-option-count')?.textContent?.trim()).toBe('5');

    options[1].click();
    fixture.detectChanges();
    await fixture.whenStable();

    expect(element.querySelector('mat-select')?.textContent).toContain('Frontend');
    expect(element.querySelector('mat-select')?.textContent).toContain('(5)');
    expect(element.querySelector('#area-detail-subtitle a')?.getAttribute('href')).toBe(
      'api/areas/frontend.json',
    );
    expect(element.querySelector('.skills-table .mat-mdc-row')?.textContent).toContain(
      'JavaScript',
    );
  });

  it('mostra mensagem quando a área não tem habilidades identificadas', () => {
    api.areas.set([makeArea({ area: 'Mobile', vagas: 3, percentual: 30 })]);
    api.resumo.set(
      makeResumo({
        skills_by_area: {
          Mobile: makeAreaSkills({ total_vagas: 3, vagas_com_tech: 0, skills: [] }),
        },
      }),
    );
    const fixture = TestBed.createComponent(AreasExplorer);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelector('#area-detail-subtitle')?.textContent).toContain(
      '3 anúncios na área. Frequência calculada sobre 0',
    );
    expect(element.querySelector('#area-detail-subtitle a')).toBeNull();
    expect(element.querySelector('.empty-message')?.textContent).toContain(
      'Nenhuma habilidade foi identificada',
    );
    expect(element.querySelectorAll('.skills-table .mat-mdc-row')).toHaveLength(0);
  });

  it('não interpreta dados como HTML ou CSS e ignora endpoint inseguro', async () => {
    const unsafe = '<svg onload="alert(1)">';
    api.areas.set([
      makeArea({
        area: unsafe,
        vagas: 2,
        percentual: 20,
        endpoint: 'https://example.test/api/areas/x.json',
      }),
    ]);
    api.resumo.set(
      makeResumo({
        skills_by_area: {
          [unsafe]: makeAreaSkills({
            total_vagas: 2,
            vagas_com_tech: 2,
            skills: [
              { nome: unsafe, grupo: unsafe, vagas: 2, percentual: 200 },
              { nome: 'Outra', grupo: 'x', vagas: 1, percentual: -5 },
            ],
          }),
        },
      }),
    );
    const fixture = TestBed.createComponent(AreasExplorer);
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const select = element.querySelector('mat-select');
    const table = element.querySelector('.skills-table');

    expect(select?.textContent).toContain(unsafe);
    expect(element.querySelectorAll('[onload]').length).toBe(0);
    expect(element.querySelector('#area-detail-subtitle a')).toBeNull();
    expect(table?.textContent).toContain(unsafe);
    expect(table?.querySelectorAll('svg').length).toBe(0);
    const fills = Array.from(table?.querySelectorAll<HTMLElement>('.bar-fill') ?? []);
    expect(fills[0].style.width).toBe('100%');
    expect(fills[1].style.width).toBe('0%');
  });
});
