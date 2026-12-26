import { ChangeDetectionStrategy, Component, signal } from '@angular/core';
import { MatTableModule } from '@angular/material/table';
import { Card } from '../../shared/ui/card/card';

interface ApiEndpoint {
  endpoint: string;
  href: string;
  description: string;
  code?: string;
}

@Component({
  selector: 'app-api-docs',
  imports: [MatTableModule, Card],
  templateUrl: './api-docs.html',
  styleUrl: './api-docs.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ApiDocs {
  protected readonly displayedColumns = ['endpoint', 'descricao', 'link'];
  protected readonly trackByEndpoint = (_: number, row: ApiEndpoint) => row.href;
  protected readonly copiedKey = signal<string | null>(null);
  protected readonly curlCommand =
    'curl -s "https://techskillsbr.diasgarcia.com/api/v2/vagas?skill=python&modalidade=remoto&limit=5" | jq .dados';

  protected readonly endpoints: readonly ApiEndpoint[] = [
    {
      endpoint: 'GET /api/v2/vagas',
      href: 'api/v2/vagas',
      description: 'Busca paginada na base histórica completa (FTS5) com filtros combinados:',
      code: '?q=&skill=&area=&modalidade=&senioridade=&fonte=&regiao=&polo=&de=&ate=&page=1&limit=20',
    },
    {
      endpoint: 'GET /api/v2/vagas/{id}',
      href: 'api/v2/docs',
      description: 'Detalhamento completo dos metadados derivados públicos de uma vaga específica',
    },
    {
      endpoint: 'GET /api/v2/filtros',
      href: 'api/v2/filtros',
      description:
        'Facetas e contagens disponíveis (áreas, fontes, modalidades, senioridades e top skills)',
    },
    {
      endpoint: 'GET /api/v2/health',
      href: 'api/v2/health',
      description: 'Saúde da API Edge e carimbo da última sincronização incremental no D1',
    },
    {
      endpoint: 'GET /api/v2/openapi.json',
      href: 'api/v2/openapi.json',
      description: 'Especificação OpenAPI 3.1 da API v2 (interface interativa em /api/v2/docs)',
    },
    {
      endpoint: 'GET /api/resumo.json',
      href: 'api/resumo.json',
      description: 'JSON estático na CDN com metadados gerais, KPIs e distribuições agregadas',
    },
    {
      endpoint: 'GET /api/areas.json',
      href: 'api/areas.json',
      description: 'JSON estático na CDN com ranking consolidado das áreas técnicas',
    },
    {
      endpoint: 'GET /api/tecnologias.json',
      href: 'api/tecnologias.json',
      description: 'JSON estático na CDN com ranking de tecnologias e habilidades',
    },
    {
      endpoint: 'GET /api/vagas-recentes.json',
      href: 'api/vagas-recentes.json',
      description: 'JSON estático dos últimos 30 dias (usado também como fallback de contingência)',
    },
  ];

  protected async copyText(key: string, text: string): Promise<void> {
    try {
      await navigator.clipboard?.writeText(text);
      this.copiedKey.set(key);
      window.setTimeout(() => {
        if (this.copiedKey() === key) this.copiedKey.set(null);
      }, 1800);
    } catch {
      // Clipboard indisponível no ambiente
    }
  }

  protected fullUrl(href: string): string {
    return new URL(href, window.location.href).toString();
  }
}
