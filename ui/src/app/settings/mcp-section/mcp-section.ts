import { Component, inject, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { FolderCli } from '../../cli/folder-cli';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { FilesNote } from '../files-note/files-note';
import { SectionHead } from '../section-head/section-head';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsItem } from '../settings-item/settings-item';

/** Settings -> MCP: the MCP servers the agent uses (mcp.json), to add and remove (the terminal's /mcp). */
@Component({
  imports: [FilesNote, FormField, Icon, LanguagePipe, SectionHead, SettingsGroup, SettingsItem],
  selector: 'mx-mcp-section',
  styleUrl: './mcp-section.scss',
  templateUrl: './mcp-section.html',
})
export class McpSection {
  protected readonly folderCli = inject(FolderCli);
  /** The server being added. */
  protected readonly newServer = signal({ name: '', command: '' });
  protected readonly serverForm = form(this.newServer);

  protected async add(): Promise<void> {
    const name = this.newServer().name.trim();
    const command = this.newServer().command.trim();
    if (name && command && (await this.folderCli.act({ do: 'mcp-add', name, command }))) {
      this.newServer.set({ name: '', command: '' });
    }
  }

  protected remove(name: string): void {
    void this.folderCli.act({ do: 'mcp-remove', name });
  }
}
