import { Component, computed, input } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';

/** Under a settings section: the files its lists are kept in (they can be edited by hand). */
@Component({
  imports: [LanguagePipe],
  selector: 'mx-files-note',
  styleUrl: './files-note.scss',
  templateUrl: './files-note.html',
})
export class FilesNote {
  readonly paths = input<(string | undefined)[]>([]);

  protected readonly shown = computed(() => this.paths().filter((path): path is string => !!path));
}
