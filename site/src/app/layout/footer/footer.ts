import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { ApiService } from '../../core/api/api.service';
import { AnalyticsLink } from '../../core/analytics/analytics-link.directive';
import { AnalyticsService } from '../../core/analytics/analytics.service';

interface Freshness {
  text: string;
  stale: boolean;
  title: string;
}

@Component({
  selector: 'app-footer',
  imports: [AnalyticsLink],
  templateUrl: './footer.html',
  styleUrl: './footer.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Footer {
  protected readonly analytics = inject(AnalyticsService);
  protected readonly currentYear = new Date().getFullYear();
  private readonly api = inject(ApiService);

  protected readonly freshness = computed<Freshness>(() => {
    const meta = this.api.resumo()?.metadados;
    const fallback: Freshness = { text: 'Dados públicos', stale: false, title: '' };
    if (!meta?.ultima_coleta) return fallback;

    const collectedAt = new Date(meta.ultima_coleta);
    if (Number.isNaN(collectedAt.getTime())) return fallback;

    const label = new Intl.DateTimeFormat('pt-BR', {
      timeZone: 'America/Sao_Paulo',
      day: '2-digit',
      month: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    }).format(collectedAt);
    const stale = meta.estado_frescor === 'atrasado';
    const text = stale ? `Dados atrasados: ${label}` : `Dados: ${label}`;
    const title = stale
      ? 'A última atualização válida da base ocorreu há mais de 24 horas.'
      : meta.coleta_parcial
        ? 'Data e hora da última atualização da base (coleta parcial: alguma fonte apresentou erro nesta rodada).'
        : 'Data e hora da última coleta completa válida.';
    return { text, stale, title };
  });
}
