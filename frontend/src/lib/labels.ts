// Plain-language names for system values shown in the interface.

export const APP_NAME = process.env.NEXT_PUBLIC_APP_NAME ?? "Business OS";

export const INDUSTRIES: { value: string; label: string }[] = [
  { value: "fashion", label: "Fashion and clothing" },
  { value: "beauty", label: "Beauty and skincare" },
  { value: "food", label: "Food, restaurants and bakeries" },
  { value: "electronics", label: "Electronics and gadgets" },
  { value: "wholesale", label: "Wholesale and distribution" },
  { value: "home", label: "Home and lifestyle" },
  { value: "digital", label: "Digital products" },
  { value: "other", label: "Something else" },
];

export const LANGUAGES: { value: string; label: string }[] = [
  { value: "en", label: "English" },
  { value: "fr", label: "French" },
  { value: "pt", label: "Portuguese" },
  { value: "ar", label: "Arabic" },
  { value: "sw", label: "Swahili" },
  { value: "ha", label: "Hausa" },
  { value: "yo", label: "Yoruba" },
  { value: "ig", label: "Igbo" },
];

// Shown first in the country picker.
export const POPULAR_COUNTRIES = ["NG", "GH", "ZA", "KE", "CI", "US", "GB", "CA"];

export const PERMISSIONS: Record<string, { label: string; hint: string }> = {
  "business.read": { label: "View the business", hint: "See the business and its details" },
  "business.update": { label: "Edit business details", hint: "Change name, time zone and language" },
  "members.read": { label: "View the team", hint: "See who has access" },
  "members.invite": { label: "Invite people", hint: "Send and cancel invitations" },
  "members.manage": { label: "Manage the team", hint: "Change roles and remove people" },
  "roles.read": { label: "View roles", hint: "See roles and what they allow" },
  "roles.manage": { label: "Manage roles", hint: "Create and edit custom roles" },
  "audit.read": { label: "View activity", hint: "See the record of sensitive actions" },
};

const ACTIONS: Record<string, string> = {
  "business.created": "Created the business",
  "business.updated": "Changed business details",
  "member.role_changed": "Changed a member's role",
  "member.removed": "Removed a member",
  "invitation.created": "Invited someone",
  "invitation.revoked": "Cancelled an invitation",
  "invitation.accepted": "Joined the business",
  "invitation.accept_denied": "Blocked an invitation from the wrong account",
  "role.created": "Created a role",
  "role.updated": "Changed a role",
  "role.deleted": "Deleted a role",
  "authz.denied": "Was refused an action",
};

export function actionLabel(action: string): string {
  return ACTIONS[action] ?? action;
}

export function languageLabel(code: string): string {
  return LANGUAGES.find((l) => l.value === code.split("-")[0])?.label ?? code;
}

export function industryLabel(value: string | null): string {
  return INDUSTRIES.find((i) => i.value === value)?.label ?? "Not set";
}
