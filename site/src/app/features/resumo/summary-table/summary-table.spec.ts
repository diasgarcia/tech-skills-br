import { TestBed } from '@angular/core/testing';
import { SummaryTable, type SummaryRow } from './summary-table';

describe('SummaryTable', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [SummaryTable] }).compileComponents();
  });

  it('renderiza rótulo, vagas, percentual e barra clamps', () => {
    const fixture = TestBed.createComponent(SummaryTable);
    const rows: SummaryRow[] = [
      { label: 'Backend', vagas: 10, percentual: 200, bold: true },
      { label: 'Frontend', vagas: 2, percentual: -5 },
    ];
    fixture.componentRef.setInput('labelHeader', 'Área');
    fixture.componentRef.setInput('rows', rows);
    fixture.componentRef.setInput('color', 'var(--green)');
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const headers = Array.from(element.querySelectorAll('th'), (th) => th.textContent?.trim());
    const bodyRows = Array.from(element.querySelectorAll('tbody tr'));
    const bars = Array.from(element.querySelectorAll<HTMLElement>('.bar-fill'));

    expect(headers).toHaveLength(4);
    expect(headers[0]).toBe('Área');
    expect(headers[1]).toBe('Vagas');
    expect(headers[2]).toBe('%');
    expect(bodyRows).toHaveLength(2);
    expect(bodyRows[0].querySelector('strong')?.textContent).toBe('Backend');
    expect(bodyRows[0].textContent).toContain('10');
    expect(bodyRows[0].textContent).toContain('200%');
    expect(bodyRows[1].querySelector('strong')).toBeNull();
    expect(bodyRows[1].textContent).toContain('Frontend');
    expect(bars[0].style.width).toBe('100%');
    expect(bars[1].style.width).toBe('0%');
    expect(bars[0].style.background).toContain('var(--green)');
    expect(element.querySelectorAll('.hide-mobile').length).toBeGreaterThan(0);
  });
});
