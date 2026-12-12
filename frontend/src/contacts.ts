/** Names and phone numbers typed before, to fill one from the other. */
export interface Contact {
  name: string
  phone: string
}

const tidy = (name: unknown) => String(name ?? '').trim().toLowerCase().replace(/\s+/g, ' ')

/** 78230 24236, +91 78230-24236 and 07823024236 are one number. */
export const tenDigits = (phone: unknown) => {
  const digits = String(phone ?? '').replace(/\D/g, '')
  return digits.length > 10 ? digits.slice(-10) : digits
}

/** The most recent phone typed for this name ('' if none). The list is oldest first. */
export function phoneOf(contacts: Contact[], name: unknown): string {
  const key = tidy(name)
  if (!key) return ''
  return [...contacts].reverse().find((c) => tidy(c.name) === key)?.phone ?? ''
}

/** Every phone typed for this name, most recent first. */
export function phonesOf(contacts: Contact[], name: unknown): string[] {
  const key = tidy(name)
  if (!key) return []
  return [...new Set([...contacts].reverse().filter((c) => tidy(c.name) === key).map((c) => c.phone))]
}

/** The name for a full phone number; a part of a number matches nothing. */
export function nameOf(contacts: Contact[], phone: unknown): string {
  const ten = tenDigits(phone)
  if (ten.length < 10) return ''
  return [...contacts].reverse().find((c) => tenDigits(c.phone) === ten)?.name ?? ''
}

export const namesIn = (contacts: Contact[]): string[] => [...new Set(contacts.map((c) => c.name))].sort()
