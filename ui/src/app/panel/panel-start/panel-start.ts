import { Component, inject } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { Panel } from '../panel';

/** The panel's start page: open the chat's files, a terminal or a web page. */
@Component({
  selector: 'mx-panel-start',
  imports: [Icon, LanguagePipe],
  templateUrl: './panel-start.html',
  styleUrl: './panel-start.scss',
})
export class PanelStart {
  protected readonly panel = inject(Panel);
}
