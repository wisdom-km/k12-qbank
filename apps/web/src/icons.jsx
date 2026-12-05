/** Outline icons from @heroicons/react. BrandMark stays a local mark. No remote font. */

import {
  AcademicCapIcon,
  ArrowPathIcon,
  ArrowRightStartOnRectangleIcon,
  Bars3Icon,
  BookOpenIcon,
  CameraIcon,
  ChartBarIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  Cog6ToothIcon,
  EyeIcon,
  EyeSlashIcon,
  HomeIcon,
  InboxIcon,
  KeyIcon,
  MagnifyingGlassIcon,
  PhotoIcon,
  ShieldCheckIcon,
  SignalIcon,
  UserIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";

const ICONS = {
  menu: Bars3Icon,
  close: XMarkIcon,
  home: HomeIcon,
  book: BookOpenIcon,
  inbox: InboxIcon,
  shield: ShieldCheckIcon,
  user: UserIcon,
  logout: ArrowRightStartOnRectangleIcon,
  eye: EyeIcon,
  "eye-off": EyeSlashIcon,
  search: MagnifyingGlassIcon,
  camera: CameraIcon,
  image: PhotoIcon,
  chevron: ChevronDownIcon,
  settings: Cog6ToothIcon,
  students: AcademicCapIcon,
  report: ChartBarIcon,
  grade: CheckCircleIcon,
  refresh: ArrowPathIcon,
  link: SignalIcon,
  key: KeyIcon,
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
  const Glyph = ICONS[name] || HomeIcon;
  return <Glyph className="icon" aria-hidden="true" />;
}
