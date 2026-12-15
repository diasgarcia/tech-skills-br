import { TestBed } from '@angular/core/testing';
import { MAT_DIALOG_DATA, MatDialogRef } from '@angular/material/dialog';
import { AnalyticsService } from '../../../core/analytics/analytics.service';
import { makeVaga } from '../../../testing/fixtures';
import { JobDetailsDialog } from './job-details-dialog';

describe('JobDetailsDialog', () => {
  const analyticsMock = { trackResource: vi.fn() };

  describe('em modo hover', () => {
    beforeEach(async () => {
      await TestBed.configureTestingModule({
        imports: [JobDetailsDialog],
        providers: [{ provide: AnalyticsService, useValue: analyticsMock }],
      }).compileComponents();
    });

    function create(vaga = makeVaga()) {
      const fixture = TestBed.createComponent(JobDetailsDialog);
      fixture.componentRef.setInput('vagaInput', vaga);
      fixture.detectChanges();
      return fixture;
    }

    it('usa diálogo com título, campos, habilidades e fecha no evento', () => {
      const vaga = makeVaga({
        titulo: 'Dev <img src=x onerror="alert(1)">',
        empresa: 'Empresa',
        area: 'Backend',
        senioridade: 'Júnior',
        localidade: 'São Paulo, SP',
        modalidade: 'Remoto',
        modalidade_declarada: true,
        regiao: 'Sudeste',
        polo: 'São Paulo',
        fonte: 'jobbol',
        tecnologias: ['<svg onload="alert(2)">', 'Python'],
        url: 'https://example.test/vaga',
        data_publicacao: '01/12/2026',
      });
      const fixture = create(vaga);
      const element = fixture.nativeElement as HTMLElement;
      const host = element;
      const closeRequested = vi.fn();
      fixture.componentInstance.closeRequested.subscribe(closeRequested);

      expect(host.getAttribute('id')).toBe('job-details');
      expect(host.getAttribute('role')).toBe('dialog');
      expect(host.getAttribute('aria-labelledby')).toBe('job-details-title');
      expect(host.classList.contains('hover-panel')).toBe(true);
      expect(element.querySelector('#job-details-title')?.textContent?.trim()).toContain(
        'Dev <img src=x',
      );
      expect(element.querySelector('#job-details-company')?.textContent?.trim()).toBe('Empresa');
      const tags = Array.from(element.querySelectorAll('#job-details-tags app-badge'));
      expect(tags.map((tag) => tag.textContent?.trim())).toEqual(['Júnior', 'Remoto · declarada']);
      expect(tags[1].getAttribute('title')).toBe('Modalidade informada oficialmente pelo portal.');
      expect(element.querySelector('#job-details-fields')?.textContent).toContain(
        'Sudeste / São Paulo',
      );
      expect(element.querySelector('#job-details-skills')?.textContent).toContain(
        '<svg onload="alert(2)">',
      );
      expect(
        element.querySelector('#job-details-skills')?.querySelectorAll('img, svg').length,
      ).toBe(0);
      expect(element.querySelectorAll('img').length).toBe(0);
      const sourceLink = element.querySelector<HTMLAnchorElement>('#job-details-link a');
      expect(sourceLink?.getAttribute('href')).toBe('https://example.test/vaga');
      expect(sourceLink?.getAttribute('target')).toBe('_blank');
      expect(sourceLink?.getAttribute('rel')).toBe('noopener noreferrer');
      expect(sourceLink?.getAttribute('title')).toBe('Abrir vaga');
      expect(sourceLink?.getAttribute('data-analytics-link')).toBe('job_source');

      const closeButton = element.querySelector<HTMLButtonElement>('.job-details-close');
      expect(closeButton?.getAttribute('aria-label')).toBe('Fechar detalhes');
      closeButton?.click();
      expect(closeRequested).toHaveBeenCalledTimes(1);
    });

    it('diferencia modalidade declarada e inferida e trata fallbacks', () => {
      const inferred = create(
        makeVaga({
          modalidade: 'Presencial',
          modalidade_declarada: false,
          senioridade: 'Estágio',
        }),
      );
      const inferredTags = Array.from(
        (inferred.nativeElement as HTMLElement).querySelectorAll('#job-details-tags app-badge'),
      );
      expect(inferredTags[1].textContent?.trim()).toBe('Presencial · inferida');
      expect(inferredTags[1].getAttribute('title')).toBe(
        'Modalidade inferida a partir do texto ou localização do anúncio.',
      );

      const unknown = create(makeVaga({ modalidade: 'Não informado', modalidade_declarada: true }));
      expect(
        (unknown.nativeElement as HTMLElement).querySelector('#job-details-tags')?.textContent,
      ).not.toContain('declarada');

      const empty = create({});
      const emptyElement = empty.nativeElement as HTMLElement;
      expect(emptyElement.querySelector('#job-details-title')?.textContent?.trim()).toBe('Vaga');
      expect(emptyElement.querySelector('#job-details-company')?.textContent?.trim()).toBe(
        'Confidencial',
      );
      expect(
        Array.from(emptyElement.querySelectorAll('#job-details-fields dd'), (dd) =>
          dd.textContent?.trim(),
        ),
      ).toEqual([
        'Não informado',
        'Não informado',
        'Não informado',
        'Não informado',
        'Não informado',
      ]);
      expect(emptyElement.querySelector('#job-details-skills')?.textContent).toContain(
        'Nenhuma habilidade identificada.',
      );
      expect(emptyElement.querySelector('#job-details-link')?.textContent).toContain(
        'Link indisponível.',
      );
      expect(emptyElement.querySelectorAll('#job-details-link a')).toHaveLength(0);
    });

    it('ignora URL insegura no link de origem', () => {
      const fixture = create(makeVaga({ url: 'javascript:alert(1)' }));
      const element = fixture.nativeElement as HTMLElement;

      expect(element.querySelectorAll('#job-details-link a')).toHaveLength(0);
      expect(element.querySelector('#job-details-link')?.textContent).toContain(
        'Link indisponível.',
      );
    });
  });

  describe('em modo modal (MatDialog)', () => {
    it('usa o MatDialogRef e não exibe o estilo de hover', async () => {
      const dialogRef = { close: vi.fn() };
      await TestBed.configureTestingModule({
        imports: [JobDetailsDialog],
        providers: [
          { provide: AnalyticsService, useValue: analyticsMock },
          { provide: MatDialogRef, useValue: dialogRef },
          { provide: MAT_DIALOG_DATA, useValue: makeVaga({ titulo: 'Vaga modal' }) },
        ],
      }).compileComponents();
      const fixture = TestBed.createComponent(JobDetailsDialog);
      fixture.detectChanges();
      const element = fixture.nativeElement as HTMLElement;
      const closeRequested = vi.fn();
      fixture.componentInstance.closeRequested.subscribe(closeRequested);

      expect(element.classList.contains('hover-panel')).toBe(false);
      expect(element.getAttribute('role')).toBeNull();
      expect(element.querySelector('#job-details-title')?.textContent?.trim()).toBe('Vaga modal');
      element.querySelector<HTMLButtonElement>('.job-details-close')?.click();

      expect(dialogRef.close).toHaveBeenCalledTimes(1);
      expect(closeRequested).not.toHaveBeenCalled();
    });
  });
});
