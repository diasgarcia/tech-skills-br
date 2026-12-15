import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ApiService } from '../../core/api/api.service';
import { makeArea, makeResumo } from '../../testing/fixtures';
import { Resumo } from './resumo';

describe('Resumo', () => {
  let api: ApiService;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Resumo],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    api = TestBed.inject(ApiService);
  });

  it('monta os KPIs e as quatro tabelas de resumo com top 8 áreas', () => {
    api.areas.set(
      Array.from({ length: 9 }, (_, index) =>
        makeArea({ area: `Área ${index + 1}`, vagas: 10 - index, percentual: 10 }),
      ),
    );
    api.resumo.set(
      makeResumo({
        habilidade_entre_areas: {
          nome: 'Inglês',
          areas: 18,
          total_areas: 18,
          media_percentual: 25.2,
        },
        regioes: [{ regiao: 'Sudeste', vagas: 7605, percentual: 54.2 }],
        modalidades: [{ modalidade: 'Presencial', vagas: 10008, percentual: 71.3 }],
        senioridades: [
          {
            senioridade: 'Estágio',
            vagas: 6,
            percentual: 60,
            endpoint: '/api/senioridades/estagio.json',
          },
        ],
      }),
    );
    const fixture = TestBed.createComponent(Resumo);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const tables = Array.from(element.querySelectorAll('table.summary-table'));

    expect(tables).toHaveLength(4);
    const areasRows = Array.from(tables[0].querySelectorAll('tbody tr'));
    expect(areasRows).toHaveLength(8);
    expect(areasRows[0].textContent).toContain('Área 1');
    expect(element.querySelector('#kpi-top-skill-count')?.textContent?.trim()).toBe(
      'Presença média por área: 25,2%',
    );
    expect(tables[1].textContent).toContain('Estágio');
    expect(tables[2].textContent).toContain('Sudeste');
    expect(tables[3].textContent).toContain('Presencial');
  });

  it('não interpreta dados como HTML ou CSS', async () => {
    const unsafe = '<svg onload="alert(1)">';
    api.areas.set([makeArea({ area: unsafe, vagas: 2, percentual: 200 })]);
    api.resumo.set(
      makeResumo({
        regioes: [{ regiao: unsafe, vagas: 2, percentual: -5 }],
        modalidades: [{ modalidade: unsafe, vagas: 2, percentual: 100 }],
        senioridades: [{ senioridade: unsafe, vagas: 2, percentual: 100 }],
      }),
    );
    const fixture = TestBed.createComponent(Resumo);
    fixture.detectChanges();
    await fixture.whenStable();
    const element = fixture.nativeElement as HTMLElement;
    const tables = Array.from(element.querySelectorAll('table.summary-table'));

    for (const table of tables) {
      expect(table.textContent).toContain(unsafe);
      expect(table.querySelectorAll('svg').length).toBe(0);
    }
    const fillIn = (table: Element) => table.querySelector<HTMLElement>('.bar-fill')?.style.width;
    expect(fillIn(tables[0])).toBe('100%');
    expect(fillIn(tables[1])).toBe('100%');
    expect(fillIn(tables[2])).toBe('0%');
    expect(fillIn(tables[3])).toBe('100%');
  });
});
