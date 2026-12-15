import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  afterRenderEffect,
  inject,
  input,
  output,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';

export type TabId = 'resumo' | 'skills' | 'areas' | 'vagas' | 'api' | 'sobre';

export interface TabItem {
  id: TabId;
  label: string;
}

export const TABS: readonly TabItem[] = [
  { id: 'resumo', label: '[1] Visão Geral' },
  { id: 'skills', label: '[2] Ranking de Habilidades' },
  { id: 'areas', label: '[3] Explorador por Área' },
  { id: 'vagas', label: '[4] Explorador de Vagas' },
  { id: 'api', label: '[5] Endpoints da API JSON' },
  { id: 'sobre', label: '[6] Sobre' },
];

@Component({
  selector: 'app-tabs-nav',
  imports: [MatButtonModule],
  templateUrl: './tabs-nav.html',
  styleUrl: './tabs-nav.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TabsNav {
  readonly activeTab = input.required<TabId>();
  readonly tabSelected = output<TabId>();

  protected readonly tabs = TABS;
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  constructor() {
    afterRenderEffect(() => {
      const active = this.activeTab();
      if (typeof window === 'undefined' || window.innerWidth > 768) return;
      const index = TABS.findIndex((tab) => tab.id === active);
      if (index < 0) return;
      const buttons = this.host.nativeElement.querySelectorAll<HTMLButtonElement>('button.nav-btn');
      buttons[index]?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
    });
  }

  protected select(id: TabId): void {
    this.tabSelected.emit(id);
  }
}
