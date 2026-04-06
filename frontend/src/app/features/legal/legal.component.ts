import { Component, Input, Output, EventEmitter, OnInit } from '@angular/core';
import { ActivatedRoute } from '@angular/router';

@Component({
  selector: 'app-legal',
  templateUrl: './legal.component.html',
  styleUrls: ['./legal.component.scss']
})
export class LegalComponent implements OnInit {
  @Input() page: 'impressum' | 'datenschutz' | 'agb' | 'versand' | 'faq' = 'impressum';
  @Output() goBack = new EventEmitter<void>();

  constructor(private route: ActivatedRoute) {}

  ngOnInit(): void {
    const routePage = this.route.snapshot.data['page'];
    if (routePage) {
      this.page = routePage;
    }
  }

  back(): void {
    this.goBack.emit();
  }
}
