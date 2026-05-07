import { Component } from '@angular/core';
import { TranslateService } from '@ngx-translate/core';

const STORAGE_KEY = 'lang';

@Component({
  selector: 'app-language-switcher',
  templateUrl: './language-switcher.component.html',
  styleUrls: ['./language-switcher.component.scss'],
})
export class LanguageSwitcherComponent {
  current: string;

  constructor(private translate: TranslateService) {
    this.current = translate.currentLang || translate.getDefaultLang() || 'de';
  }

  switch(lang: 'de' | 'en'): void {
    this.translate.use(lang);
    localStorage.setItem(STORAGE_KEY, lang);
    this.current = lang;
  }
}
