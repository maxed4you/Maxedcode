import { AttachedFile } from './attached-file';

/** A message cut into what its bubble shows: the quotes above, the files, the text. */
export interface MessageParts {
  quotes: string[];
  files: AttachedFile[];
  text: string;
}
