import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { AnalyticsLink } from './analytics-link.directive';
import { AnalyticsService } from './analytics.service';

@Component({
  imports: [AnalyticsLink],
  template: `
    <a appAnalyticsLink="github" href="#">GitHub</a>
    <a appAnalyticsLink="email@example.test" href="#">Inválido</a>
  `,
})
class Host {}

describe('AnalyticsLink', () => {
  it('marca o atributo e envia o recurso clicado para o serviço', () => {
    const trackResource = vi.fn();
    TestBed.configureTestingModule({
      imports: [Host],
      providers: [{ provide: AnalyticsService, useValue: { trackResource } }],
    });
    const fixture = TestBed.createComponent(Host);
    fixture.detectChanges();
    const links = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLAnchorElement>('a'),
    );

    expect(links[0].getAttribute('data-analytics-link')).toBe('github');
    expect(links[1].getAttribute('data-analytics-link')).toBe('email@example.test');
    links[0].click();
    links[1].click();

    expect(trackResource).toHaveBeenNthCalledWith(1, 'github');
    expect(trackResource).toHaveBeenNthCalledWith(2, 'email@example.test');
  });
});
