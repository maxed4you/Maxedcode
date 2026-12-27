/** The address the server gives a file of this PC at (pictures in cards and the lightbox). */
export function fileUrl(path: string): string {
  return '/api/raw?path=' + encodeURIComponent(path);
}
