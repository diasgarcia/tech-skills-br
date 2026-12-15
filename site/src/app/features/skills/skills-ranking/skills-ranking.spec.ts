import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ApiService } from '../../../core/api/api.service';
import { makeTecnologia } from '../../../testing/fixtures';
import { SkillsRanking } from './skills-ranking';

describe('SkillsRanking', () => {
  let api: ApiService;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SkillsRanking],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    api = TestBed.inject(ApiService);
  });

  function render() {
    const fixture = TestBed.createComponent(SkillsRanking);
    fixture.detectChanges();
    return fixture;
  }

  it('renderiza o ranking com posição, categoria, vagas, frequência e barra', () => {
    api.tecnologias.set([
      makeTecnologia({
        posicao: 1,
        nome: 'Hardware',
        grupo: 'suporte_infra',
        vagas: 3349,
        percentual_total: 23.9,
      }),
      makeTecnologia({
        posicao: 2,
        nome: 'Python',
        grupo: 'linguagens',
        vagas: 1772,
        percentual_total: 12.6,
      }),
    ]);
    const fixture = render();
    const element = fixture.nativeElement as HTMLElement;
    const rows = Array.from(element.querySelectorAll('.skills-table .mat-mdc-row'));

    expect(rows).toHaveLength(2);
    expect(rows[0].textContent).toContain('1');
    expect(rows[0].textContent).toContain('Hardware');
    expect(rows[0].textContent).toContain('suporte_infra');
    expect(rows[0].textContent).toContain('3349');
    expect(rows[0].textContent).toContain('23.9%');
    expect(rows[0].querySelector('.bar-fill') as HTMLElement).toBeTruthy();
    expect((rows[0].querySelector('.bar-fill') as HTMLElement).style.width).toBe('23.9%');
  });

  it('filtra por nome ou grupo em minúsculas mantendo a tabela sincronizada', () => {
    api.tecnologias.set([
      makeTecnologia({ posicao: 1, nome: 'Hardware', grupo: 'suporte_infra' }),
      makeTecnologia({ posicao: 2, nome: 'Python', grupo: 'linguagens' }),
    ]);
    const fixture = render();
    const element = fixture.nativeElement as HTMLElement;
    const input = element.querySelector<HTMLInputElement>('input')!;

    input.value = 'PYTHON';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    expect(element.querySelectorAll('.skills-table .mat-mdc-row')).toHaveLength(1);
    expect(element.querySelector('.skills-table .mat-mdc-row')?.textContent).toContain('Python');

    input.value = 'suport';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    expect(element.querySelector('.skills-table .mat-mdc-row')?.textContent).toContain('Hardware');

    input.value = '';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    expect(element.querySelectorAll('.skills-table .mat-mdc-row')).toHaveLength(2);
  });

  it('limpa a busca pelo botão e exibe estado vazio quando nada corresponde', () => {
    api.tecnologias.set([
      makeTecnologia({ posicao: 1, nome: 'Hardware', grupo: 'suporte_infra' }),
      makeTecnologia({ posicao: 2, nome: 'Python', grupo: 'linguagens' }),
    ]);
    const fixture = render();
    const element = fixture.nativeElement as HTMLElement;
    const input = element.querySelector<HTMLInputElement>('input')!;

    expect(element.querySelector('.field-clear-btn')).toBeNull();

    input.value = 'nao-existe-xyz';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();

    expect(element.querySelectorAll('.skills-table .mat-mdc-row')).toHaveLength(0);
    expect(element.querySelector('.empty-message')?.textContent).toContain(
      'Nenhuma habilidade encontrada',
    );

    const clearBtn = element.querySelector<HTMLButtonElement>('.field-clear-btn');
    expect(clearBtn).toBeTruthy();
    clearBtn!.click();
    fixture.detectChanges();

    expect(input.value).toBe('');
    expect(element.querySelectorAll('.skills-table .mat-mdc-row')).toHaveLength(2);
    expect(element.querySelector('.empty-message')).toBeNull();
  });

  it('não interpreta dados como HTML nem CSS', () => {
    const unsafe = '<svg onload="alert(1)">';
    api.tecnologias.set([
      makeTecnologia({
        posicao: 1,
        nome: unsafe,
        grupo: unsafe,
        vagas: 2,
        percentual_total: '50%; color: red' as unknown as number,
      }),
    ]);
    const fixture = render();
    const element = fixture.nativeElement as HTMLElement;
    const row = element.querySelector('.skills-table .mat-mdc-row');

    expect(row?.textContent).toContain(unsafe);
    expect(row?.querySelectorAll('svg').length).toBe(0);
    expect((row?.querySelector('.bar-fill') as HTMLElement).style.width).toBe('0%');
  });
});
