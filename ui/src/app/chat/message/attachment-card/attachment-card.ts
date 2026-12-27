import { Component, computed, inject, input, output, signal } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Panel } from '../../../panel/panel';
import { fileUrl } from '../../../server/file-url';
import { Icon } from '../../../shared/icon/icon';
import { Lightbox } from '../../../shared/lightbox/lightbox';
import { PICTURE } from '../constants/picture-files';
import { AttachedFile } from '../interfaces/attached-file';
import { sizeText } from '../size-text';

/**
 * One attached file as a card: a picture is its thumbnail (a click opens the lightbox over all pictures of the
 * message), any other file an icon with its name and size (a click opens it in the side panel). In the input it
 * can be removed, and shows its upload.
 */
@Component({
  selector: 'mx-attachment-card',
  imports: [Icon, LanguagePipe],
  templateUrl: './attachment-card.html',
  styleUrl: './attachment-card.scss',
})
export class AttachmentCard {
  private readonly language = inject(Language);
  private readonly lightbox = inject(Lightbox);
  private readonly panel = inject(Panel);

  readonly file = input.required<AttachedFile>();
  /** All files of the message: the lightbox walks their pictures. */
  readonly gallery = input<AttachedFile[]>([]);
  /** A picture pasted or dropped that is not on the disk yet: its address in the page. */
  readonly previewUrl = input('');
  readonly loading = input(false);
  /** How much of the upload is done, 0 to 100. */
  readonly progress = input(0);
  readonly error = input('');
  readonly removable = input(false);
  /** Above a sent message: a larger thumbnail; `alone`: the message's only picture, shown at its own size. */
  readonly inMessage = input(false);
  readonly alone = input(false);
  readonly removed = output<void>();
  /** A click on a card whose upload failed: try again. */
  readonly retry = output<void>();

  /** The picture would not load (deleted since, or not a picture): a plain file card. */
  private readonly brokenPicture = signal(false);

  protected readonly isPicture = computed(() => PICTURE.test(this.file().name) && !this.brokenPicture());
  protected readonly src = computed(() => this.previewUrl() || fileUrl(this.file().path));
  protected readonly note = computed(() => {
    if (this.error()) return this.error();
    if (this.loading()) return this.language.text('attUploading');
    const extension = this.file().name.match(/\.([^.]{1,8})$/)?.[1];
    return [extension?.toUpperCase(), sizeText(this.file().size, this.language)].filter(Boolean).join(' · ');
  });
  protected readonly title = computed(() => {
    const file = this.file();
    return [file.name, this.note(), file.path && !file.sha ? file.path : ''].filter(Boolean).join('\n');
  });

  protected pictureFailed(): void {
    if (!this.previewUrl()) this.brokenPicture.set(true);
  }

  protected open(from: HTMLElement): void {
    if (this.error()) {
      this.retry.emit();
      return;
    }
    const file = this.file();
    if (!file.path) return;
    if (!this.isPicture()) {
      void this.panel.openPath(file.path);
      return;
    }
    const pictures = this.gallery().filter((other) => other.path && PICTURE.test(other.name));
    const list = (pictures.length ? pictures : [file]).map((picture) => ({
      name: picture.name,
      src: fileUrl(picture.path),
      size: picture.size,
      path: picture.path,
    }));
    this.lightbox.open(list, Math.max(0, list.findIndex((picture) => picture.path === file.path)), from);
  }
}
