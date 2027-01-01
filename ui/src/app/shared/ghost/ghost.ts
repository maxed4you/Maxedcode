import { Component, input } from '@angular/core';

/** The temporary chat's mascot: a ghost whose face is maxedcode's own ">_", a wink and a blinking cursor. */
@Component({
  selector: 'mx-ghost',
  templateUrl: './ghost.html',
  styleUrl: './ghost.scss',
})
export class Ghost {
  /** Its height in pixels. */
  readonly size = input(104);
}
