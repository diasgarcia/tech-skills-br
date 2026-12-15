import { TestBed } from '@angular/core/testing';
import { TabsNav, type TabId } from './tabs-nav';

describe('TabsNav', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [TabsNav] }).compileComponents();
  });

  it('renderiza as seis abas e marca a aba ativa', () => {
    const fixture = TestBed.createComponent(TabsNav);
    fixture.componentRef.setInput('activeTab', 'areas');
    fixture.detectChanges();
    const buttons = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>('button'),
    );

    expect(buttons.map((button) => button.textContent?.trim())).toEqual([
      '[1] Visão Geral',
      '[2] Ranking de Habilidades',
      '[3] Explorador por Área',
      '[4] Explorador de Vagas',
      '[5] Endpoints da API JSON',
      '[6] Sobre',
    ]);
    expect(buttons[2].classList.contains('active')).toBe(true);
    expect(buttons[2].getAttribute('aria-selected')).toBe('true');
    expect(buttons[0].getAttribute('aria-selected')).toBe('false');
  });

  it('emite a aba selecionada ao clicar', () => {
    const fixture = TestBed.createComponent(TabsNav);
    fixture.componentRef.setInput('activeTab', 'resumo');
    fixture.detectChanges();
    const emitted: TabId[] = [];
    fixture.componentInstance.tabSelected.subscribe((tab) => emitted.push(tab));
    const buttons = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>('button'),
    );

    buttons[3].click();
    buttons[5].click();

    expect(emitted).toEqual(['vagas', 'sobre']);
  });
});
