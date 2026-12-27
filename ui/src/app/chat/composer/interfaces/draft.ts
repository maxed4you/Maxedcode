import { AttachedFile } from '../../message/interfaces/attached-file';

/** What a chat's input holds and has not sent: its text, the files attached and the text quoted. */
export interface Draft {
  text: string;
  files: AttachedFile[];
  quotes: string[];
}
