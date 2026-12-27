/** A picture the lightbox can show. `path`: the file on this PC (its folder can be opened); none for a pasted one. */
export interface LightboxPicture {
  name: string;
  src: string;
  size?: number;
  path?: string;
}
