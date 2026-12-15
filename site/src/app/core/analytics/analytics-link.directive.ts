import { Directive, inject, input } from '@angular/core';
import { AnalyticsService } from './analytics.service';

@Directive({
  selector: 'a[appAnalyticsLink]',
  host: {
    '[attr.data-analytics-link]': 'appAnalyticsLink()',
    '(click)': 'onClick()',
  },
})
export class AnalyticsLink {
  private readonly analytics = inject(AnalyticsService);

  readonly appAnalyticsLink = input.required<string>();

  onClick(): void {
    this.analytics.trackResource(this.appAnalyticsLink());
  }
}
