import { ChangeDetectionStrategy, Component } from '@angular/core';
import { Card } from '../../shared/ui/card/card';

@Component({
  selector: 'app-sobre',
  imports: [Card],
  templateUrl: './sobre.html',
  styleUrl: './sobre.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class Sobre {}
