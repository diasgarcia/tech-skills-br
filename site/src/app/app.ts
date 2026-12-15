import { DOCUMENT } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { ApiService } from './core/api/api.service';
import { AnalyticsService } from './core/analytics/analytics.service';
import { ApiDocs } from './features/api-docs/api-docs';
import { AreasExplorer } from './features/areas/areas-explorer/areas-explorer';
import { ConsentDialog } from './features/privacy/consent-dialog/consent-dialog';
import { Resumo } from './features/resumo/resumo';
import { SkillsRanking } from './features/skills/skills-ranking/skills-ranking';
import { Sobre } from './features/sobre/sobre';
import { VagasExplorer } from './features/vagas/vagas-explorer/vagas-explorer';
import { Footer } from './layout/footer/footer';
import { TabsNav, type TabId } from './layout/tabs-nav/tabs-nav';

const TABLE_TABS: readonly TabId[] = ['skills', 'areas', 'vagas'];

@Component({
  selector: 'app-root',
  imports: [
    MatButtonModule,
    TabsNav,
    Footer,
    Resumo,
    SkillsRanking,
    AreasExplorer,
    VagasExplorer,
    ApiDocs,
    Sobre,
    ConsentDialog,
  ],
  templateUrl: './app.html',
  styleUrl: './app.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App {
  protected readonly api = inject(ApiService);
  private readonly analytics = inject(AnalyticsService);
  private readonly document = inject(DOCUMENT);

  protected readonly activeTab = signal<TabId>('resumo');
  protected readonly selectedArea = signal<string | null>(null);
  protected readonly isTableTab = computed(() => TABLE_TABS.includes(this.activeTab()));

  protected readonly statusMessage = computed(() => {
    if (this.api.loading()) return 'Carregando dados...';
    if (this.api.error()) return 'Não foi possível carregar os dados. Tente novamente.';
    return '';
  });

  constructor() {
    void this.api.load();
    effect(() => {
      const isTableTab = this.isTableTab();
      this.document.documentElement.classList.toggle('table-tab-active', isTableTab);
      this.document.body?.classList.toggle('table-tab-active', isTableTab);
    });
  }

  protected setTab(tabId: TabId): void {
    if (TABLE_TABS.includes(tabId)) {
      window.scrollTo(0, 0);
    }
    this.activeTab.set(tabId);
    this.analytics.selectTab(tabId);
  }

  protected openArea(areaName: string): void {
    this.selectedArea.set(areaName);
    this.setTab('areas');
  }
}
