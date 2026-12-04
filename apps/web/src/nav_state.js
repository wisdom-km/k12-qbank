/** In-page focus shared by the sidebar and the page. Default keeps every block mounted. */

let teacherView = "overview";
let adminView = "all";
let intakeBadge = 0;
const teacherListeners = new Set();
const adminListeners = new Set();
const badgeListeners = new Set();

function emit(listeners) {
  for (const listener of listeners) listener();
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
  emit(adminListeners);
}

export function resetAdminView() {
  adminView = "all";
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
