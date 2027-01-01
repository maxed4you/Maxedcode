import { Component, input } from '@angular/core';

/** The drawing behind the name on the start screen: a grid that fades out, and lines that run along it to the badge. */
@Component({
  selector: 'mx-start-scene',
  templateUrl: './start-scene.html',
  styleUrl: './start-scene.scss',
})
export class StartScene {
  /** More than the name stands in the middle (the ghost over its name): the drawing leaves room for it. */
  readonly tall = input(false);
}
