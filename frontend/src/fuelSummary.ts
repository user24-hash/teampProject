/** A trip's fuel, each line with how it is worked out. Parts that are not known are left out. */
export interface TripFuel {
  openingKm?: number | null
  closingKm?: number | null
  openingFuel?: number | null
  refuels?: number | null
  closingFuel?: number | null
  expectedKmpl?: number | null
}

const has = (v: number | null | undefined): v is number => v !== null && v !== undefined && !Number.isNaN(v)
const round = (v: number, places: number) => Math.round(v * 10 ** places) / 10 ** places

/** The figures: km run, fuel used (opening + refuels - closing), expected (km / expected km per litre). */
export function fuelFigures(t: TripFuel) {
  const km = has(t.openingKm) && has(t.closingKm) && t.closingKm >= t.openingKm ? round(t.closingKm - t.openingKm, 1) : null
  const used = has(t.openingFuel) && has(t.closingFuel) ? round(t.openingFuel + (t.refuels ?? 0) - t.closingFuel, 2) : null
  const expected = km !== null && has(t.expectedKmpl) && t.expectedKmpl > 0 ? round(km / t.expectedKmpl, 2) : null
  return { km, used, expected, over: used !== null && expected !== null && used > expected * 1.15 }
}

export function fuelLines(t: TripFuel): string[] {
  const { km, used, expected } = fuelFigures(t)
  const lines: string[] = []
  if (km !== null) lines.push(`Km run: ${t.closingKm} − ${t.openingKm} = ${km} km`)
  if (used !== null) {
    const refuels = t.refuels ? ` + ${t.refuels}` : ''
    lines.push(`Fuel used: ${t.openingFuel}${refuels} − ${t.closingFuel} = ${used} L`)
  }
  if (expected !== null) lines.push(`Expected fuel: ${km} ÷ ${t.expectedKmpl} = ${expected} L`)
  if (used !== null && expected !== null) {
    const diff = round(used - expected, 2)
    const pct = expected ? Math.round((100 * Math.abs(diff)) / expected) : 0
    lines.push(diff > 0 ? `Difference: ${used} − ${expected} = ${diff} L more (${pct}%)`
      : diff < 0 ? `Difference: ${expected} − ${used} = ${-diff} L less (${pct}%)` : 'Difference: none')
  }
  return lines
}

/** The rule under the lines, for whoever reads them. */
export const FUEL_RULE = 'Fuel used = opening + refuels − closing. Expected = km run ÷ expected km/L. Red: more than 15% over.'
