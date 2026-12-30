import { Component, computed, inject, input, output } from '@angular/core';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { SETTINGS_PLACES } from '../constants/settings-places';
import { SETTINGS_PARTS } from '../constants/settings-sections';
import { splitCommand } from '../split-command';

/** One row found: its name, where it is ("Voice / How it hears") and how to get there. */
interface Found {
  name: string;
  place: string;
  icon: string;
  section: string;
  tab: string;
}

/** What the settings' search found: rows whose name, line or section has the words; a click opens the row's place. */
@Component({
  imports: [Icon, LanguagePipe],
  selector: 'mx-settings-found',
  styleUrl: './settings-found.scss',
  templateUrl: './settings-found.html',
})
export class SettingsFound {
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);

  readonly words = input.required<string>();
  /** A row was opened: the search has done its work. */
  readonly opened = output<void>();

  /** Every row, with the text the words are looked for in: its name, the line under it, its tab and section. */
  private readonly all = computed(() => {
    const t = (key: string) => this.language.text(key);
    const sections = SETTINGS_PARTS.flatMap((part) => part.sections);
    return SETTINGS_PLACES.flatMap((place) => {
      const section = sections.find((one) => one.key === place.section)!;
      const where = [splitCommand(t(section.textKey)).name, place.tabKey ? t(place.tabKey) : ''].filter(Boolean).join(' / ');
      return place.rows.map((key) => {
        const name = this.language.has(key) ? splitCommand(t(key)).name : key;
        const about = this.language.has(key + 'Sub') ? t(key + 'Sub') : '';
        return { name, place: where, icon: section.icon, section: place.section, tab: place.tab ?? '', text: `${name} ${about} ${where}`.toLowerCase() };
      });
    });
  });
  /** Those with every word in them; a word in the name itself comes first. */
  protected readonly found = computed<Found[]>(() => {
    const words = this.words().toLowerCase().split(/\s+/).filter(Boolean);
    const inName = (row: Found) => words.every((word) => row.name.toLowerCase().includes(word));
    return this.all()
      .filter((row) => words.every((word) => row.text.includes(word)))
      .sort((a, b) => Number(inName(b)) - Number(inName(a)));
  });

  protected open(row: Found): void {
    this.layout.openSettings(row.section, row.tab, row.name);
    this.opened.emit();
  }

  /** Enter in the search field: the first one. */
  openFirst(): void {
    const [first] = this.found();
    if (first) this.open(first);
  }
}
