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
    'curl -s https://diasgarcia.github.io/tech-skills-br/api/modalidades/remoto.json | jq .[0:5]';

  protected readonly endpoints: readonly ApiEndpoint[] = [
    {
      endpoint: 'GET /api/resumo.json',
      href: 'api/resumo.json',
      description: 'Metadados gerais, KPIs e distribuições de áreas e regiões',
    },
    {
      endpoint: 'GET /api/areas.json',
      href: 'api/areas.json',
      description: 'Ranking consolidado de todas as áreas técnicas com contagens e percentuais',
    },
    {
      endpoint: 'GET /api/tecnologias.json',
      href: 'api/tecnologias.json',
      description: 'Ranking de tecnologias e habilidades identificadas nos anúncios',
    },
    {
      endpoint: 'GET /api/vagas.json',
      href: 'api/vagas.json',
      description: 'Base completa com todos os anúncios catalogados',
    },
    {
      endpoint: 'GET /api/vagas-recentes.json',
      href: 'api/vagas-recentes.json',
      description: 'Anúncios publicados nos últimos 30 dias, no momento da geração',
    },
    {
      endpoint: 'GET /api/fontes/index.json',
      href: 'api/fontes/index.json',
      description: 'Catálogo de portais e acesso por fonte em',
      code: '/api/fontes/{slug}.json',
    },
    {
      endpoint: 'GET /api/areas/index.json',
      href: 'api/areas/index.json',
      description: 'Catálogo de áreas e acesso por área em',
      code: '/api/areas/{slug}.json',
    },
    {
      endpoint: 'GET /api/modalidades/index.json',
      href: 'api/modalidades/index.json',
      description: 'Catálogo de modalidades e acesso por regime em',
      code: '/api/modalidades/{slug}.json',
    },
    {
      endpoint: 'GET /api/senioridades/index.json',
      href: 'api/senioridades/index.json',
      description: 'Catálogo de senioridades e acesso por nível em',
      code: '/api/senioridades/{slug}.json',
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
