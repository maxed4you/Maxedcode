import { Component, inject } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { Menus } from '../../shared/menu/menus';
import { ChatSection } from '../chat-section/chat-section';
import { SETTINGS_SECTIONS } from '../constants/settings-sections';
import { GeneralSection } from '../general-section/general-section';

/** The settings over the window: the sections on the left, the one picked on the right. Esc closes it. */
@Component({
  selector: 'mx-settings-dialog',
  imports: [ChatSection, GeneralSection, Icon, LanguagePipe],
  templateUrl: './settings-dialog.html',
  styleUrl: './settings-dialog.scss',
  host: { '(document:keydown.escape)': 'closeOnEscape()' },
})
export class SettingsDialog {
  protected readonly layout = inject(Layout);
  private readonly menus = inject(Menus);

  protected readonly sections = SETTINGS_SECTIONS;

  protected closeOnEscape(): void {
    if (this.menus.current()) return; // the innermost first: a menu over the dialog closes before it
    this.layout.settingsOpen.set(false);
  }

  protected clickOutside(event: MouseEvent): void {
    if (event.target === event.currentTarget) this.layout.settingsOpen.set(false);
  }
}
