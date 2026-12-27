import { Component, inject, input } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Panel } from '../../../panel/panel';
import { Icon } from '../../../shared/icon/icon';
import { fileName } from '../../message/message-format';
import { ChangedFile } from '../interfaces/changed-file';

/** The files a turn changed, one row each (+added −removed lines); a click opens the file. */
@Component({
  selector: 'mx-changed-files',
  imports: [Icon, LanguagePipe],
  templateUrl: './changed-files.html',
  styleUrl: './changed-files.scss',
})
export class ChangedFiles {
  protected readonly panel = inject(Panel);
  protected readonly fileName = fileName;

  readonly files = input.required<ChangedFile[]>();
}
