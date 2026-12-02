// Ore espresse in minuti dalla mezzanotte; date in formato ISO (YYYY-MM-DD), ora locale.
export const DAY_START = 7 * 60 + 30
export const DAY_END = 24 * 60 // mezzanotte (mostrata come 24:00)
export const STEP = 5
/** Un'aula libera che verrà occupata entro questi minuti (compresi) è "in scadenza" (righine gialle). */
export const FREE_SOON_MINUTES = 30

export const toMinutes = (hhmm) => {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + m
}

export const fmtTime = (minutes) =>
  `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`

const pad = (n) => String(n).padStart(2, '0')
export const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
export const todayIso = () => isoDate(new Date())

export const nowMinutes = () => {
  const d = new Date()
  return Math.min(DAY_END, Math.max(DAY_START, d.getHours() * 60 + d.getMinutes()))
}

export const addDays = (iso, n) => {
  const [y, m, d] = iso.split('-').map(Number)
  return isoDate(new Date(y, m - 1, d + n))
}

export const isValidIso = (s) => typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s) && !isNaN(new Date(s))

export const formatDateLong = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString('it-IT', { weekday: 'long', day: 'numeric', month: 'long' })
}

export const formatDateTime = (isoDateTime) =>
  new Date(isoDateTime).toLocaleString('it-IT', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

/**
 * Stato di un'aula al minuto `t`, dati gli eventi della giornata (ordinati per inizio).
 * Gli eventi consecutivi o sovrapposti sono uniti per calcolare "occupata fino alle";
 * `names` elenca (senza ripetizioni) i nomi di tutti gli eventi uniti, es. "Biologia, Psicologia cognitiva".
 * Un'aula `unusable` non è mai libera: se non è prenotata è "non utilizzabile" (free e event a null/false).
 */
export function roomStatus(events, t, { unusable = false } = {}) {
  const sorted = [...events].sort((a, b) => toMinutes(a.start) - toMinutes(b.start))
  const current = sorted.filter((e) => toMinutes(e.start) <= t && t < toMinutes(e.end))
  if (current.length) {
    let until = Math.max(...current.map((e) => toMinutes(e.end)))
    for (const e of sorted) if (toMinutes(e.start) <= until && toMinutes(e.end) > until) until = toMinutes(e.end)
    const merged = sorted.filter((e) => toMinutes(e.end) > t && toMinutes(e.start) <= until)
    const names = [...new Set(merged.map((e) => e.name))].join(', ')
    return { free: false, event: current[0], until, names, text: `Occupata fino alle ${fmtTime(until)}` }
  }
  const next = sorted.find((e) => toMinutes(e.start) > t)
  if (unusable) return { free: false, unusable: true, event: null, next, soon: false, text: 'Non utilizzabile' }
  return {
    free: true,
    event: null,
    next,
    soon: !!next && toMinutes(next.start) - t <= FREE_SOON_MINUTES,
    text: next ? `Libera fino alle ${next.start}` : 'Libera per il resto della giornata',
  }
}

/** Etichetta breve di un'aula: "Aula 1 (Ex Manifattura, ...)" → "Aula 1" */
export const shortRoomName = (name) => (name || '').split(' (')[0].trim()
