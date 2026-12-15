import { TestBed } from '@angular/core/testing';
import type { Resumo } from '../../../core/api/api.types';
import { makeResumo } from '../../../testing/fixtures';
import { KpiCards } from './kpi-cards';

describe('KpiCards', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [KpiCards] }).compileComponents();
  });

  function create(resumo: Resumo | null = null) {
    const fixture = TestBed.createComponent(KpiCards);
    fixture.componentRef.setInput('resumo', resumo);
    fixture.detectChanges();
    return fixture;
  }

  it('mostra a presença entre áreas, não o total de citações', () => {
    const fixture = create(
      makeResumo({
        habilidade_entre_areas: {
          nome: 'Inglês',
          areas: 18,
          total_areas: 18,
          media_percentual: 22,
        },
      }),
    );
    const element = fixture.nativeElement as HTMLElement;
    const card = element.querySelector('#kpi-top-skill')?.closest('app-card');
    const count = element.querySelector('#kpi-top-skill-count');

    expect(card?.querySelector('.card-title')?.textContent?.trim()).toBe(
      'Skill com maior presença',
    );
    expect(element.querySelector('#kpi-top-skill')?.textContent?.trim()).toBe('Inglês');
    expect(count?.textContent?.trim()).toBe('Presença média por área: 22,0%');
    expect(count?.getAttribute('title')).toContain('18 de 18 áreas');
    expect(count?.getAttribute('title')).toContain('Não é o percentual da base inteira');
  });

  it('mantém zero com uma casa decimal', () => {
    const fixture = create(
      makeResumo({
        habilidade_entre_areas: {
          nome: 'Skill',
          areas: 1,
          total_areas: 18,
          media_percentual: 0,
        },
      }),
    );
    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelector('#kpi-top-skill-count')?.textContent?.trim()).toBe(
      'Presença média por área: 0,0%',
    );
  });

  it('sem habilidades limpa dados e explicação anteriores', () => {
    const fixture = TestBed.createComponent(KpiCards);
    fixture.componentRef.setInput(
      'resumo',
      makeResumo({
        habilidade_entre_areas: { nome: 'Inglês', areas: 1, total_areas: 2, media_percentual: 10 },
      }),
    );
    fixture.detectChanges();
    fixture.componentRef.setInput('resumo', makeResumo({ habilidade_entre_areas: null }));
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelector('#kpi-top-skill')?.textContent?.trim()).toBe('--');
    expect(element.querySelector('#kpi-top-skill-count')?.textContent?.trim()).toBe('--');
    expect(element.querySelector('#kpi-top-skill-count')?.getAttribute('title')).toBeNull();
  });

  it('exibe totais, período e modalidade dominante', () => {
    const fixture = create(
      makeResumo({
        metadados: {
          total_vagas: 14031,
          total_empresas: 5610,
          periodo: '01/01/2026 a 09/12/2026',
        },
        modalidades: [{ modalidade: 'Presencial', vagas: 10008, percentual: 71.3 }],
      }),
    );
    const element = fixture.nativeElement as HTMLElement;

    expect(element.querySelector('#kpi-total')?.textContent?.trim()).toBe('14.031');
    expect(element.querySelector('#kpi-periodo')?.textContent?.trim()).toBe(
      'Período: 01/01/2026 a 09/12/2026',
    );
    expect(element.querySelector('#kpi-empresas')?.textContent?.trim()).toBe('5.610');
    expect(element.querySelector('#kpi-top-mod-title')?.textContent?.trim()).toBe(
      'Modalidade: Presencial',
    );
    expect(element.querySelector('#kpi-top-mod-value')?.textContent?.trim()).toBe('71.3%');
    expect(element.querySelector('#kpi-top-mod-sub')?.textContent?.trim()).toBe(
      '10.008 vagas nesta modalidade',
    );
  });

  it('mostra placeholders antes do carregamento e quando não há modalidade', () => {
    const element = create(null).nativeElement as HTMLElement;

    expect(element.querySelector('#kpi-total')?.textContent?.trim()).toBe('--');
    expect(element.querySelector('#kpi-periodo')?.textContent?.trim()).toBe('--');
    expect(element.querySelector('#kpi-top-mod-title')?.textContent?.trim()).toBe(
      'Modalidade Dominante',
    );
    expect(element.querySelector('#kpi-top-mod-value')?.textContent?.trim()).toBe('--');
    expect(element.querySelector('#kpi-top-mod-sub')?.textContent?.trim()).toBe('--');
  });
});
