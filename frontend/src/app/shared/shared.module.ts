import { NgModule } from '@angular/core';
import { CommonModule } from '@angular/common';
import { TranslateModule } from '@ngx-translate/core';

// SharedModule re-exports common modules so child feature components don't
// each need to repeat the imports list. TranslateModule is re-exported
// (not re-initialised — the loader is configured in AppModule.forRoot only)
// so the `| translate` pipe is available everywhere.
@NgModule({
  declarations: [],
  imports: [CommonModule, TranslateModule],
  exports: [CommonModule, TranslateModule],
})
export class SharedModule { }
