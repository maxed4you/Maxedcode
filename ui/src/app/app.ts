import { Component } from '@angular/core';
import { LanguagePipe } from './language/language-pipe';
import { Icon } from './shared/icon/icon';

/** The window: the sidebar with projects and chats, the chat in the middle, the panel on the right. */
@Component({
  selector: 'mx-root',
  imports: [Icon, LanguagePipe],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {}
