import { Pipe, PipeTransform, inject } from '@angular/core';
import { Language } from './language';

/**
 * {{ 'key' | language }} or {{ 'key' | language: { n: 3 } }}: the text of a key of maxedcode/texts.csv in the
 * language shown now.
 *
 * Not pure on purpose: the key stays the same when the user picks another language, and a pure pipe would keep
 * showing the old text. The work is one lookup in an object, and with signals the template runs again only
 * when the language (or something else it shows) changes.
 */
@Pipe({ name: 'language', pure: false })
export class LanguagePipe implements PipeTransform {
  private readonly language = inject(Language);

  transform(key: string, values?: Record<string, string | number>): string {
    return this.language.text(key, values);
  }
}
