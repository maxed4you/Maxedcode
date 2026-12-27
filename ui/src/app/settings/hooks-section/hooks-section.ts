import { Component, inject } from '@angular/core';
import { FolderCli } from '../../cli/folder-cli';
import { LanguagePipe } from '../../language/language-pipe';
import { FilesNote } from '../files-note/files-note';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

@Component({
  imports: [FilesNote, LanguagePipe, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-hooks-section',
  styleUrl: './hooks-section.scss',
  templateUrl: './hooks-section.html',
})
/** Settings -> Hooks: the hooks of settings.json (edited in that file; the window shows them). */
export class HooksSection {
  protected readonly folderCli = inject(FolderCli);
}
