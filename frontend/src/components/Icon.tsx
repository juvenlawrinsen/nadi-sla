const paths = {
  refresh: "M20 10a8 8 0 1 0-1.5 7M20 4v6h-6",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5",
  right: "m9 5 7 7-7 7",
  down: "m5 9 7 7 7-7",
  close: "M5 5l14 14M5 19 19 5",
  document: "M6 3h8l5 5v13H5V3h1Zm8 0v6h5M9 13h6m-6 4h6",
  copy: "M9 9h11v12H9zM15 6V3H4v12h2",
  check: "m4 12 5 5L20 6",
  time: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-5v5l3 2",
  lock: "M5 10h14v11H5zm3 0V7a4 4 0 0 1 8 0v3m-4 4v3",
  sort: "M8 19V4L4 8M8 4l4 4m4-3v15l4-4m-4 4-4-4",
  database: "M3 6c0-5 18-5 18 0s-18 5-18 0v12c0 5 18 5 18 0V6m-18 6c0 5 18 5 18 0",
  alert: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v6m0 3v.1",
  signal: "M2 12h5l3-8 4 16 3-8h5",
};
export default function Icon({ name, size = 16 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
