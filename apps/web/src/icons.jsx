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
};

export function Icon({ name }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name] || PATHS.home} />
    </svg>
  );
}
