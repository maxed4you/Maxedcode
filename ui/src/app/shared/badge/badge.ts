import { Component, input } from '@angular/core';

/** maxedcode's ">_" badge. */
@Component({
  selector: 'mx-badge',
  templateUrl: './badge.html',
  styleUrl: './badge.scss',
})
export class Badge {
  /** Its side in pixels. */
  readonly size = input(22);
}
