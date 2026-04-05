import { Component, Input, Output, EventEmitter } from '@angular/core';

@Component({
  selector: 'app-legal',
  templateUrl: './legal.component.html',
  styleUrls: ['./legal.component.scss']
})
export class LegalComponent {
  @Input() page: 'impressum' | 'datenschutz' | 'agb' | 'versand' | 'faq' = 'impressum';
  @Output() goBack = new EventEmitter<void>();

  back(): void {
    this.goBack.emit();
  }
}
