import { TestBed } from '@angular/core/testing';
import { Bar } from './bar';

describe('Bar', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [Bar] }).compileComponents();
  });

  it('limita a largura entre 0 e 100 e ignora valores inválidos', async () => {
    const fixture = TestBed.createComponent(Bar);
    const fill = () =>
      (fixture.nativeElement as HTMLElement).querySelector<HTMLElement>('.bar-fill');

    fixture.componentRef.setInput('percent', 150);
    fixture.detectChanges();
    expect(fill()?.style.width).toBe('100%');

    fixture.componentRef.setInput('percent', -5);
    fixture.detectChanges();
    expect(fill()?.style.width).toBe('0%');

    fixture.componentRef.setInput('percent', '50%; color: red');
    fixture.detectChanges();
    expect(fill()?.style.width).toBe('0%');

    fixture.componentRef.setInput('percent', 42.5);
    fixture.componentRef.setInput('color', 'var(--green)');
    fixture.detectChanges();
    expect(fill()?.style.width).toBe('42.5%');
    expect(fill()?.style.background).toContain('var(--green)');
  });
});
