import { Component, inject, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { FolderCli } from '../../cli/folder-cli';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { Language } from '../../language/language';
import { ModalService } from '../../shared/modal/modal';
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
  // back from the browser after a sign-in (here or in the terminal): the list shows it at once
  host: { '(window:focus)': 'reload()' },
})
export class McpSection {
  private readonly language = inject(Language);
  private readonly modal = inject(ModalService);
  protected readonly folderCli = inject(FolderCli);
  /** The server whose sign-in page is open in the browser now. */
  protected readonly signingIn = signal('');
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

  /** Asked first: its options in mcp.json (keys, folders) go with it and could not be put back. */
  protected async remove(name: string): Promise<void> {
    const ask = { content: this.language.text('mcpRemoveAsk', { name }), confirmLabel: this.language.text('remove'), danger: true };
    if (await this.modal.confirm(ask)) await this.folderCli.act({ do: 'mcp-remove', name });
  }

  /** OAuth: the browser opens the server's sign-in page; the list shows it signed in once that is done. */
  protected async signIn(name: string): Promise<void> {
    this.signingIn.set(name);
    try {
      await this.folderCli.act({ do: 'mcp-login', name });
    } finally {
      this.signingIn.set('');
      await this.reload(); // signed in or not, the list as the files say now
    }
  }

  protected reload(): Promise<void> {
    return this.folderCli.reload().catch(() => undefined);
  }

  protected signOut(name: string): void {
    void this.folderCli.act({ do: 'mcp-logout', name });
  }
}
