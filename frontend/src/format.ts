/** Converte "1.500,50", "1500,50" ou "1500.50" em centavos, sem passar por float. */
export function parseBRLToCents(raw: string): number {
  let value = raw.replace(/\s/g, '');
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(value)) value = value.replaceAll('.', '');
  const match = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(value);
  const cents = match ? Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0')) : NaN;
  if (!Number.isSafeInteger(cents)) {
    throw new Error('Valor inválido. Use um formato como 100,00 ou 1.500,00.');
  }
  return cents;
}

export function formatBRL(cents: number): string {
  const abs = Math.abs(cents);
  const reais = Math.floor(abs / 100).toLocaleString('pt-BR');
  return `${cents < 0 ? '−' : ''}R$ ${reais},${String(abs % 100).padStart(2, '0')}`;
}

/** Duas casas, para 79,96% não aparecer como 80%. Zero nunca leva sinal. */
export function formatPercent(percent: number, showPlus = false): string {
  const text = percent.toLocaleString('pt-BR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
    signDisplay: showPlus ? 'exceptZero' : 'negative',
  });
  return `${text.replace('-', '−')}%`;
}

const MONTH_STYLES = {
  long: { month: 'long', year: 'numeric' }, // janeiro de 2027
  name: { month: 'long' }, // janeiro
  short: { month: 'short' }, // jan
} as const;

export function formatMonth(year: number, month: number, style: keyof typeof MONTH_STYLES): string {
  return new Date(year, month - 1, 1)
    .toLocaleDateString('pt-BR', MONTH_STYLES[style])
    .replace('.', '');
}

/** "2027-01-20" vira "qua, 20 de jan". */
export function formatDay(isoDate: string): string {
  return new Date(`${isoDate}T00:00`).toLocaleDateString('pt-BR', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  }).replaceAll('.', '');
}

export function toIsoDate(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${String(date.getDate()).padStart(2, '0')}`;
}

export function escapeHtml(text: string): string {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}
