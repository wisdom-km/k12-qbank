/** One Tabler outline icon per file. No barrel import, so the bundle stays small. BrandMark stays local. */

import IconAlertTriangle from "@tabler/icons-react/dist/esm/icons/IconAlertTriangle.mjs";
import IconArchive from "@tabler/icons-react/dist/esm/icons/IconArchive.mjs";
import IconArrowDown from "@tabler/icons-react/dist/esm/icons/IconArrowDown.mjs";
import IconArrowUp from "@tabler/icons-react/dist/esm/icons/IconArrowUp.mjs";
import IconPin from "@tabler/icons-react/dist/esm/icons/IconPin.mjs";
import IconArrowsExchange from "@tabler/icons-react/dist/esm/icons/IconArrowsExchange.mjs";
import IconBooks from "@tabler/icons-react/dist/esm/icons/IconBooks.mjs";
import IconCamera from "@tabler/icons-react/dist/esm/icons/IconCamera.mjs";
import IconChevronDown from "@tabler/icons-react/dist/esm/icons/IconChevronDown.mjs";
import IconCircleCheck from "@tabler/icons-react/dist/esm/icons/IconCircleCheck.mjs";
import IconDatabase from "@tabler/icons-react/dist/esm/icons/IconDatabase.mjs";
import IconEye from "@tabler/icons-react/dist/esm/icons/IconEye.mjs";
import IconEyeOff from "@tabler/icons-react/dist/esm/icons/IconEyeOff.mjs";
import IconFileSpreadsheet from "@tabler/icons-react/dist/esm/icons/IconFileSpreadsheet.mjs";
import IconFileTypePdf from "@tabler/icons-react/dist/esm/icons/IconFileTypePdf.mjs";
import IconHeartbeat from "@tabler/icons-react/dist/esm/icons/IconHeartbeat.mjs";
import IconHome from "@tabler/icons-react/dist/esm/icons/IconHome.mjs";
import IconInbox from "@tabler/icons-react/dist/esm/icons/IconInbox.mjs";
import IconKey from "@tabler/icons-react/dist/esm/icons/IconKey.mjs";
import IconLink from "@tabler/icons-react/dist/esm/icons/IconLink.mjs";
import IconLock from "@tabler/icons-react/dist/esm/icons/IconLock.mjs";
import IconLogout from "@tabler/icons-react/dist/esm/icons/IconLogout.mjs";
import IconMenu2 from "@tabler/icons-react/dist/esm/icons/IconMenu2.mjs";
import IconPencil from "@tabler/icons-react/dist/esm/icons/IconPencil.mjs";
import IconMinus from "@tabler/icons-react/dist/esm/icons/IconMinus.mjs";
import IconPhoto from "@tabler/icons-react/dist/esm/icons/IconPhoto.mjs";
import IconPlus from "@tabler/icons-react/dist/esm/icons/IconPlus.mjs";
import IconPhotoSearch from "@tabler/icons-react/dist/esm/icons/IconPhotoSearch.mjs";
import IconQrcode from "@tabler/icons-react/dist/esm/icons/IconQrcode.mjs";
import IconRefresh from "@tabler/icons-react/dist/esm/icons/IconRefresh.mjs";
import IconReportAnalytics from "@tabler/icons-react/dist/esm/icons/IconReportAnalytics.mjs";
import IconRestore from "@tabler/icons-react/dist/esm/icons/IconRestore.mjs";
import IconRobot from "@tabler/icons-react/dist/esm/icons/IconRobot.mjs";
import IconSchool from "@tabler/icons-react/dist/esm/icons/IconSchool.mjs";
import IconSearch from "@tabler/icons-react/dist/esm/icons/IconSearch.mjs";
import IconSettings from "@tabler/icons-react/dist/esm/icons/IconSettings.mjs";
import IconShieldCheck from "@tabler/icons-react/dist/esm/icons/IconShieldCheck.mjs";
import IconStairsDown from "@tabler/icons-react/dist/esm/icons/IconStairsDown.mjs";
import IconTag from "@tabler/icons-react/dist/esm/icons/IconTag.mjs";
import IconTimeline from "@tabler/icons-react/dist/esm/icons/IconTimeline.mjs";
import IconUser from "@tabler/icons-react/dist/esm/icons/IconUser.mjs";
import IconUserPlus from "@tabler/icons-react/dist/esm/icons/IconUserPlus.mjs";
import IconUsers from "@tabler/icons-react/dist/esm/icons/IconUsers.mjs";
import IconX from "@tabler/icons-react/dist/esm/icons/IconX.mjs";

const ICONS = {
  menu: IconMenu2,
  close: IconX,
  home: IconHome,
  book: IconBooks,
  inbox: IconInbox,
  shield: IconShieldCheck,
  user: IconUser,
  "user-plus": IconUserPlus,
  logout: IconLogout,
  eye: IconEye,
  "eye-off": IconEyeOff,
  search: IconSearch,
  camera: IconCamera,
  image: IconPhoto,
  photo: IconPhotoSearch,
  plus: IconPlus,
  minus: IconMinus,
  qr: IconQrcode,
  chevron: IconChevronDown,
  settings: IconSettings,
  students: IconSchool,
  roster: IconUsers,
  report: IconReportAnalytics,
  grade: IconRobot,
  refresh: IconRefresh,
  link: IconLink,
  lock: IconLock,
  alert: IconAlertTriangle,
  key: IconKey,
  edit: IconPencil,
  archive: IconArchive,
  pin: IconPin,
  "arrow-up": IconArrowUp,
  "arrow-down": IconArrowDown,
  restore: IconRestore,
  tag: IconTag,
  spreadsheet: IconFileSpreadsheet,
  database: IconDatabase,
  timeline: IconTimeline,
  heartbeat: IconHeartbeat,
  pdf: IconFileTypePdf,
  handover: IconArrowsExchange,
  stairs: IconStairsDown,
  check: IconCircleCheck,
};

export function BrandMark({ src = "", large = false }) {
  const box = large
    ? "inline-flex items-center justify-center w-full h-full rounded-2xl shrink-0 overflow-hidden"
    : "inline-flex items-center justify-center w-8 h-8 rounded shrink-0 overflow-hidden";
  if (src) {
    return (
      <span className={box + " bg-light-surface-container-low"}>
        <img src={src} alt="" className="w-full h-full object-cover" />
      </span>
    );
  }
  return (
    <span className={box + " bg-light-primary text-light-on-primary"} aria-hidden="true">
      <svg className={large ? "w-14 h-14" : "w-5 h-5"} viewBox="0 0 24 24" fill="currentColor">
        <path d="M6.2 18.6c2.6-1.4 4-3.8 4.2-7.4H7.6V8.8h3.6C11.5 5.8 12.5 3.8 14.9 2.8l1.6 2c-1.5.7-2.2 2-2.5 4h3.4v2.4h-3.6c-.3 2.6-1.5 4.5-3.4 5.7z" />
      </svg>
    </span>
  );
}

export function Icon({ name }) {
  const Glyph = ICONS[name] || IconHome;
  return <Glyph className="icon" stroke={1.75} aria-hidden="true" />;
}
