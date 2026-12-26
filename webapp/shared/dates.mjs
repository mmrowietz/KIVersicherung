/** Fachliche Tage: Kalendertage in Deutschland, unabhängig von der Zeitzone des Geräts. Zeitstempel vom Server sind UTC. */
const calendar = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', year: 'numeric', month: '2-digit', day: '2-digit' });

const dayAt = (moment) => {
  const parts = Object.fromEntries(calendar.formatToParts(moment).map(({ type, value }) => [type, value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
};

/** Heutiger fachlicher Tag im Format JJJJ-MM-TT, auf Wunsch um Kalendertage verschoben. */
export function today(offset = 0) {
  const day = new Date(dayAt(new Date()) + 'T00:00:00Z');
  day.setUTCDate(day.getUTCDate() + offset);
  return day.toISOString().slice(0, 10);
}

const clock = new Intl.DateTimeFormat('de-DE', { timeZone: 'Europe/Berlin', hour: '2-digit', minute: '2-digit' });

/** Tag und Uhrzeit eines Zeitstempels in Deutschland. */
export const momentOf = (value) => `${dayAt(new Date(value))}, ${clock.format(new Date(value))} Uhr`;

/** Kalendertag für Kunden, etwa 1. Februar 2027. */
export const dayText = (day) => new Intl.DateTimeFormat('de-DE', { timeZone: 'UTC', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(`${day}T00:00:00Z`));

/** Fachlicher Tag eines Zeitstempels. Reine Datumsangaben bleiben unverändert. */
export const dayOf = (value) => (value.length > 10 ? dayAt(new Date(value)) : value);
