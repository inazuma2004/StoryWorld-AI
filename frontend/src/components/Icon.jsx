/** Pictos de l'atelier : trait unique 2px, angles francs, 20×20. */
const PATHS = {
  edit: <path d="M4 16h3l8.5-8.5-3-3L4 13v3zM11 6l3 3" />,
  redo: (
    <>
      <path d="M15.5 8A6 6 0 1 0 16 12" />
      <path d="M16 3.5V8h-4.5" />
    </>
  ),
  up: <path d="M10 16V4M5 9l5-5 5 5" />,
  down: <path d="M10 4v12M5 11l5 5 5-5" />,
  star: <path d="M10 2.8l2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L2.8 8.1l5-.7z" />,
  download: <path d="M10 3v10M5.5 8.5L10 13l4.5-4.5M4 17h12" />,
  archive: <path d="M3 4h14v4H3zM4.5 8v8h11V8M8 11h4" />,
  history: (
    <>
      <path d="M3.5 10A6.5 6.5 0 1 0 6 4.9" />
      <path d="M3 3v4h4M10 6.5V10l2.5 2" />
    </>
  ),
  review: <path d="M4 4h12v9H9l-4 3v-3H4zM7 8h6M7 10.5h4" />,
  book: <path d="M3 4.5C5.5 3.5 8 3.8 10 5.2c2-1.4 4.5-1.7 7-.7V16c-2.5-1-5-.7-7 .7-2-1.4-4.5-1.7-7-.7zM10 5.2v11.5" />,
  read: <path d="M2 10s3-5.5 8-5.5S18 10 18 10s-3 5.5-8 5.5S2 10 2 10zM10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z" />,
  plus: <path d="M10 4v12M4 10h12" />,
  copy: <path d="M7 7h9v9H7zM4 13V4h9" />,
  trash: <path d="M4 6h12M8 6V4h4v2M5.5 6l.8 10h7.4l.8-10" />,
  close: <path d="M5 5l10 10M15 5L5 15" />,
  check: <path d="M4 10.5l4 4L16 6" />,
  play: <path d="M6 4l10 6-10 6z" />,
};

export default function Icon({ name, size = 18, filled = false }) {
  return (
    <svg
      className="icon"
      width={size}
      height={size}
      viewBox="0 0 20 20"
      fill={filled ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="square"
      strokeLinejoin="miter"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}
