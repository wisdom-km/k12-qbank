/** Inline icons. No icon font and no remote stylesheet. */

const PATHS = {
  menu: "M4 7h16M4 12h16M4 17h16",
  close: "M6 6l12 12M18 6L6 18",
  home: "M4 11.5 12 4l8 7.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1z",
  book: "M6 4.5h11a2 2 0 0 1 2 2V20H8a2 2 0 0 0-2 2V4.5zM6 4.5A2.5 2.5 0 0 0 3.5 7",
  inbox: "M4 13l2.2-7h11.6L20 13M4 13v5.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V13M4 13h4.2l1.2 2.2h5.2L16 13H20",
  shield: "M12 3.5 19 6.2v5.4c0 4.2-2.8 7.2-7 8.9-4.2-1.7-7-4.7-7-8.9V6.2z",
  user: "M12 12.2a3.6 3.6 0 1 0-3.6-3.6A3.6 3.6 0 0 0 12 12.2zM5.2 19.2c1.4-2.4 3.8-3.6 6.8-3.6s5.4 1.2 6.8 3.6",
  logout: "M10 7V5.5A1.5 1.5 0 0 1 11.5 4h6A1.5 1.5 0 0 1 19 5.5v13a1.5 1.5 0 0 1-1.5 1.5h-6A1.5 1.5 0 0 1 10 18.5V17M4 12h10M11 9l3 3-3 3",
  eye: "M2.5 12S6 6.5 12 6.5 21.5 12 21.5 12 18 17.5 12 17.5 2.5 12 2.5 12zM12 14.5a2.5 2.5 0 1 0-2.5-2.5 2.5 2.5 0 0 0 2.5 2.5z",
  search: "M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zM16.5 16.5 21 21",
  camera: "M8 8.5h1.2L10.4 7h3.2l1.2 1.5H16a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2zM12 16a3 3 0 1 0-3-3 3 3 0 0 0 3 3z",
  image: "M5 6.5h14a1.5 1.5 0 0 1 1.5 1.5v9A1.5 1.5 0 0 1 19 18.5H5A1.5 1.5 0 0 1 3.5 17V8A1.5 1.5 0 0 1 5 6.5zM8 11.2a1.2 1.2 0 1 0-1.2-1.2A1.2 1.2 0 0 0 8 11.2zM6.5 16.5l3.2-3.2 2.1 2.1 2.4-2.6 3.3 3.7",
  chevron: "M6 9.5 12 15.5 18 9.5",
  settings: "M12 8.2a3.8 3.8 0 1 0 3.8 3.8A3.8 3.8 0 0 0 12 8.2zM4.6 13.1l1.3.4.7 1.2-1 1.7 1.5 1.5 1.7-1 1.2.7.4 1.3h2.1l.4-1.3 1.2-.7 1.7 1 1.5-1.5-1-1.7.7-1.2 1.3-.4v-2.2l-1.3-.4-.7-1.2 1-1.7-1.5-1.5-1.7 1-1.2-.7L14.1 3h-2.1l-.4 1.3-1.2.7-1.7-1-1.5 1.5 1 1.7-.7 1.2-1.3.4z",
  students: "M4 10.5 12 5l8 5.5-8 5.5zM7 12.8V17l5 2.6 5-2.6v-4.2",
  report: "M7 3.5h7.2L18.5 8v11.5a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1v-15a1 1 0 0 1 1-1zM14 3.8V8h3.8M8.2 14.2l2.1-2.4 1.7 1.5 3-3.4",
  grade: "M6 4.5h12A1.5 1.5 0 0 1 19.5 6v12a1.5 1.5 0 0 1-1.5 1.5H6A1.5 1.5 0 0 1 4.5 18V6A1.5 1.5 0 0 1 6 4.5zM8 12.2l2.3 2.3 5.6-5.8",
};

export function BrandMark({ src = "" }) {
  if (src) {
    return (
      <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-surface-container-low shrink-0 overflow-hidden">
        <img src={src} alt="" className="w-full h-full object-cover" />
      </span>
    );
  }
  return (
    <span className="inline-flex items-center justify-center w-8 h-8 rounded bg-light-primary text-light-on-primary shrink-0" aria-hidden="true">
      <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor">
        <path d="M6.2 18.6c2.6-1.4 4-3.8 4.2-7.4H7.6V8.8h3.6C11.5 5.8 12.5 3.8 14.9 2.8l1.6 2c-1.5.7-2.2 2-2.5 4h3.4v2.4h-3.6c-.3 2.6-1.5 4.5-3.4 5.7z" />
      </svg>
    </span>
  );
}

export function Icon({ name }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name] || PATHS.home} />
    </svg>
  );
}
