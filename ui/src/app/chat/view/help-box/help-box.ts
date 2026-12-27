import { Component } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { CLI_ONLY_COMMANDS } from '../../composer/constants/cli-only-commands';
import { WINDOW_COMMANDS } from '../../composer/constants/window-commands';

/** /help: the commands the window understands, and where the terminal's other commands are. */
@Component({
  selector: 'mx-help-box',
  imports: [LanguagePipe],
  templateUrl: './help-box.html',
  styleUrl: './help-box.scss',
})
export class HelpBox {
  protected readonly commands = [...WINDOW_COMMANDS, ...CLI_ONLY_COMMANDS];
}
