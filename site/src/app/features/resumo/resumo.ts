import { ChangeDetectionStrategy, Component, computed, inject, output } from '@angular/core';
import { ApiService } from '../../core/api/api.service';
import { Card } from '../../shared/ui/card/card';
import { KpiCards } from './kpi-cards/kpi-cards';
import { SummaryTable, type SummaryRow } from './summary-table/summary-table';

@Component({
  selector: 'app-resumo',
  imports: [KpiCards, SummaryTable, Card],
  templateUrl: './resumo.html',
  styleUrl: './resumo.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Resumo {
  protected readonly api = inject(ApiService);
  readonly areaSelected = output<string>();

  protected readonly areasRows = computed<SummaryRow[]>(() =>
    (this.api.areas() ?? []).slice(0, 8).map((item) => ({
      label: item.area ?? 'Não informado',
      vagas: item.vagas,
      percentual: item.percentual,
      bold: true,
    })),
  );

  protected readonly senioridadesRows = computed<SummaryRow[]>(() =>
    (this.api.resumo()?.senioridades ?? []).map((item) => ({
      label: item.senioridade ?? 'Não informado',
      vagas: item.vagas,
      percentual: item.percentual,
    })),
  );

  protected readonly regioesRows = computed<SummaryRow[]>(() =>
    (this.api.resumo()?.regioes ?? []).map((item) => ({
      label: item.regiao ?? 'Não informado',
      vagas: item.vagas,
      percentual: item.percentual,
    })),
  );

  protected readonly modalidadesRows = computed<SummaryRow[]>(() =>
    (this.api.resumo()?.modalidades ?? []).map((item) => ({
      label: item.modalidade ?? 'Não informado',
      vagas: item.vagas,
      percentual: item.percentual,
    })),
  );
}
