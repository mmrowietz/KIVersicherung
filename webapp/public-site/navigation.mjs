/** Menü und Seitentitel des öffentlichen Auftritts. „Vertrag widerrufen“ bleibt immer im Menü und in der Fußzeile. */
export const publicLinks = [['start', 'Start', 'grid'], ['produkte', 'Produkte', 'layers'], ['antrag', 'Antrag', 'file'],
  ['widerruf', 'Vertrag widerrufen', 'file'], ['todesfall', 'Todesfall melden', 'file'], ['zugang', 'Zugang einrichten', 'lock']];

/** Angebot und Bestätigung gehören zur Antragsstrecke. */
export const menuEntry = (page) => (['nachweis', 'angebot'].includes(page) ? 'antrag' : page);

const TITLES = { start: 'Versicherung für Ihren Alltag', produkte: 'Produkte', antrag: 'Antrag', nachweis: 'Antrag bestätigen', angebot: 'Ihr Angebot',
  widerruf: 'Vertrag widerrufen', todesfall: 'Todesfall melden', uebernahme: 'Vertrag übernehmen', zugang: 'Zugang einrichten' };
export const publicTitle = (page) => TITLES[page] ?? 'Seite nicht gefunden';
