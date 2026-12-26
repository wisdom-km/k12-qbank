/** In-page focus shared by the sidebar and the page. Default keeps every block mounted. */

let teacherView = "overview";
let adminView = savedAdminView();
let intakeBadge = 0;
let gradingBadge = 0;
const teacherListeners = new Set();
const adminListeners = new Set();
const badgeListeners = new Set();
const gradingListeners = new Set();
const shellListeners = new Set();

function emit(listeners) {
  for (const listener of listeners) listener();
}

/** A refresh keeps the administrator on the same desk. Only the desk name is stored. */
function savedAdminView() {
  try {
    return window.sessionStorage.getItem("k12.admin.view") || "brand";
  } catch {
    return "brand"; // storage is blocked in this browser
  }
}

function saveAdminView(value) {
  try {
    window.sessionStorage.setItem("k12.admin.view", value);
    return true;
  } catch {
    return false; // storage is blocked in this browser
  }
}

export function getTeacherView() {
  return teacherView;
}

export function subscribeTeacherView(listener) {
  teacherListeners.add(listener);
  return () => teacherListeners.delete(listener);
}

export function focusTeacherView(value) {
  teacherView = value;
  emit(teacherListeners);
}

export function resetTeacherView() {
  teacherView = "overview";
  emit(teacherListeners);
}

export function getAdminView() {
  return adminView;
}

export function subscribeAdminView(listener) {
  adminListeners.add(listener);
  return () => adminListeners.delete(listener);
}

export function focusAdminView(value) {
  adminView = value;
  saveAdminView(value);
  emit(adminListeners);
  emit(shellListeners);
}

export function subscribeShellClose(listener) {
  shellListeners.add(listener);
  return () => shellListeners.delete(listener);
}

export function resetAdminView() {
  adminView = "brand";
  saveAdminView("brand");
  emit(adminListeners);
}

export function getIntakeBadge() {
  return intakeBadge;
}

export function subscribeIntakeBadge(listener) {
  badgeListeners.add(listener);
  return () => badgeListeners.delete(listener);
}

export function setIntakeBadge(value) {
  const next = Number(value) || 0;
  if (next === intakeBadge) return;
  intakeBadge = next;
  emit(badgeListeners);
}

export function getGradingBadge() {
  return gradingBadge;
}

export function subscribeGradingBadge(listener) {
  gradingListeners.add(listener);
  return () => gradingListeners.delete(listener);
}

export function setGradingBadge(value) {
  const next = Number(value) || 0;
  if (next === gradingBadge) return;
  gradingBadge = next;
  emit(gradingListeners);
}

/** A saved decision or a new photo makes both badges stale. The shell reads them again. */
const badgeRefreshListeners = new Set();

export function subscribeBadgeRefresh(listener) {
  badgeRefreshListeners.add(listener);
  return () => badgeRefreshListeners.delete(listener);
}

export function requestBadgeRefresh() {
  emit(badgeRefreshListeners);
}
