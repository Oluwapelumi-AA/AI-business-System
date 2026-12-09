// A full page load, used only when the signed-in identity changes (log out, session
// expired, MFA needed). It discards every cached query so no data from the previous
// session can be shown.
export function hardNavigate(path: string) {
  window.location.assign(path);
}
