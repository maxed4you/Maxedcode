/** One row of a menu. `label` is a text already in the user's language (Language.text). */
export interface MenuItem {
  label: string;
  /** A second, smaller line under the label. */
  sub?: string;
  /** A value shown on the right ("32K"). */
  value?: string;
  /** An icon of icons.ts. */
  icon?: string;
  /** A check mark: the row is the current choice. */
  checked?: boolean;
  /** Red: the row deletes or stops something. */
  danger?: boolean;
  /** A tooltip. */
  title?: string;
  /** A longer description, shown in a box under the list while the row is highlighted. */
  detail?: string;
  /** The rows of a menu that opens beside this row. */
  submenu?: () => MenuItem[];
  run?: () => void;
}

/** A heading between rows. */
export interface MenuHeading {
  heading: string;
}

/** A row, a heading, or '-' for a line between rows (SEPARATOR in constants/separator.ts). */
export type MenuEntry = MenuItem | MenuHeading | '-';
