import { Service, computed, inject } from '@angular/core';
import { FolderCli } from '../../cli/folder-cli';
import { CliCommand } from './interfaces/cli-command';

/** The skills and custom commands of the open chat's folder: the "/" menu offers them. */
@Service()
export class CliCommands {
  private readonly folderCli = inject(FolderCli);

  readonly list = computed<CliCommand[]>(() => {
    const data = this.folderCli.data();
    if (!data) return [];
    return [
      ...data.commands.map((c): CliCommand => ({ name: c.name, description: c.description ?? '', kind: 'command' })),
      ...data.skills.map((c): CliCommand => ({ name: c.name, description: c.description ?? '', kind: 'skill' })),
    ];
  });

  load(folder: string): Promise<void> {
    return this.folderCli.load(folder);
  }

  has(name: string): boolean {
    return this.list().some((command) => command.name === name);
  }
}
