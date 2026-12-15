import { TestBed } from '@angular/core/testing';
import { Sobre } from './sobre';

describe('Sobre', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [Sobre] }).compileComponents();
  });

  it('exibe o texto do projeto e o link da wiki', () => {
    const fixture = TestBed.createComponent(Sobre);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const paragraphs = Array.from(element.querySelectorAll('.about-copy p'));
    const link = element.querySelector<HTMLAnchorElement>('.about-source a');

    expect(paragraphs).toHaveLength(5);
    expect(paragraphs[0].textContent).toContain('O Tech Skills Brasil organiza dados');
    expect(paragraphs[4].textContent).toContain('não é um portal de empregos');
    expect(link?.getAttribute('href')).toBe('https://github.com/diasgarcia/tech-skills-br/wiki');
    expect(link?.getAttribute('target')).toBe('_blank');
    expect(link?.getAttribute('rel')).toBe('noopener noreferrer');
    expect(link?.textContent).toBe('Leia mais na wiki do projeto ↗');
  });
});
