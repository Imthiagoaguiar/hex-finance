import type { BudgetStatus, CategoryReport, MonthlyReport, MonthTotal, Transaction } from './api';
import { escapeHtml, formatBRL, formatMonth, formatPercent } from './format';

export interface Row extends Transaction {
  id: number;
  installment: string | null; // "1/3"
  recurring: 'active' | 'ended' | null; // null: lançamento avulso ou parcela
}

const STATUS: Record<BudgetStatus, { icon: string; label: string; color: string; ink: string }> = {
  OK: { icon: '✓', label: 'OK', color: '#0aac23', ink: '#ffffff' },
  ALERTA: { icon: '!', label: 'Alerta', color: '#fbb315', ink: '#0b0b0b' },
  ESTOURADO: { icon: '✕', label: 'Estourado', color: '#dc3c3d', ink: '#ffffff' },
};

const empty = (text: string) => `<p class="text-sm text-zinc-500 py-8 text-center">${text}</p>`;

function tile(label: string, value: string, note: string, dark = false): string {
  const box = dark ? 'bg-zinc-950 border-zinc-900 text-white' : 'bg-white border-zinc-200';
  const muted = dark ? 'text-zinc-400' : 'text-zinc-500';
  return `
    <div class="rounded-2xl border p-5 min-w-0 ${box}">
      <p class="text-xs font-medium ${muted}">${label}</p>
      <p class="text-2xl font-semibold tracking-tight mt-2 break-words">${value}</p>
      <p class="text-[11px] font-mono mt-1 break-words ${muted}">${note}</p>
    </div>`;
}

export function summaryView(r: MonthlyReport): string {
  return [
    tile('Receitas', formatBRL(r.income_cents), `${r.income_cents}¢`),
    tile(
      'Despesas',
      formatBRL(r.expenses_cents),
      `${r.fixed_expenses_cents} fixas + ${r.variable_expenses_cents} variáveis`,
    ),
    tile('Saldo líquido', formatBRL(r.balance_cents), `${r.income_cents} − ${r.expenses_cents}`, true),
    r.savings_rate_percent === null
      ? tile('Taxa de poupança', '—', 'Sem receitas no mês')
      : tile(
          'Taxa de poupança',
          formatPercent(r.savings_rate_percent),
          `${r.balance_cents} ÷ ${r.income_cents} × 100`,
        ),
  ].join('');
}

function changeTile(comparison: MonthlyReport['comparison']): string {
  const label = 'Variação das despesas';
  if (comparison === null) return tile(label, '—', 'O mês ainda não começou');

  const { current_cents: current, previous_cents: previous, change_percent: change, until_day: day } = comparison;
  const period = day === null ? 'mês inteiro × mês inteiro' : `até o dia ${day} × mesmo período do mês anterior`;
  if (change === null) return tile(label, '—', `Sem base anterior (${period})`);
  return tile(
    label,
    formatPercent(change, true),
    `(${current} − ${previous}) ÷ ${previous} × 100<br>${period}`,
  );
}

function projectionTile(p: MonthlyReport['projection'], daysInMonth: number): string {
  const label = 'Projeção de fechamento';
  if (p === null) return tile(label, '—', 'Só existe para o mês atual');
  return tile(
    label,
    formatBRL(p.projected_cents),
    `${p.committed_cents} + ${p.variable_until_today_cents} ÷ dia ${p.day} × ${daysInMonth} dias<br>fixas e agendadas + ritmo das variáveis`,
  );
}

export function comparisonView(r: MonthlyReport, daysInMonth: number): string {
  return changeTile(r.comparison) + projectionTile(r.projection, daysInMonth);
}

export function historyView(history: MonthTotal[], average: number | null): string {
  const max = Math.max(...history.map((m) => m.expenses_cents));
  if (max === 0) return empty('Nenhuma despesa nesses meses.');

  const bars = history
    .map((m, index) => {
      const name = formatMonth(m.year, m.month, 'long');
      const selected = index === history.length - 1;
      return `
        <div class="group relative flex-1 h-full flex flex-col justify-end items-center outline-none" tabindex="0"
             aria-label="${name}: ${formatBRL(m.expenses_cents)}">
          <div class="w-6 rounded-t group-hover:opacity-80 group-focus:opacity-80 ${selected ? 'bg-zinc-950' : 'bg-zinc-400'}"
               style="height: ${(m.expenses_cents / max) * 100}%"></div>
          <div class="hidden group-hover:block group-focus:block absolute z-10 bottom-full mb-1 whitespace-nowrap rounded-lg bg-white border border-zinc-200 shadow px-3 py-2 text-xs">
            <strong class="block">${formatBRL(m.expenses_cents)}</strong>
            <span class="text-zinc-500">${name} · ${m.expenses_cents}¢</span>
          </div>
        </div>`;
    })
    .join('');

  const line =
    average === null
      ? ''
      : `<div class="absolute inset-x-0 h-0 pointer-events-none" style="bottom: ${(average / max) * 100}%; border-top: 1.5px dashed #52525b"></div>`;

  const labels = history
    .map(
      (m) => `
        <div class="flex-1 min-w-0 text-center text-[11px] text-zinc-500">
          <span class="block">${formatMonth(m.year, m.month, 'short')}</span>
          <span class="block text-zinc-950">${Math.round(m.expenses_cents / 100).toLocaleString('pt-BR')}</span>
        </div>`,
    )
    .join('');

  return `
    <p class="text-xs text-zinc-600 mb-6">${
      average === null
        ? 'Média: ainda não há meses fechados'
        : `<span class="inline-block w-5 align-middle mr-1.5" style="border-top: 1.5px dashed #52525b"></span>Média dos meses fechados: ${formatBRL(average)}`
    }</p>
    <div class="relative h-36 flex border-b border-zinc-300">${bars}${line}</div>
    <div class="flex mt-2">${labels}</div>
    <p class="text-[11px] text-zinc-500 mt-2">Valores em R$, arredondados. Passe o mouse para ver os centavos.</p>`;
}

function limitView(c: CategoryReport): string {
  const name = escapeHtml(c.category);
  const input = `
    <label class="flex items-center gap-1.5">Limite R$
      <input data-limit="${name}" inputmode="decimal" placeholder="sem limite"
             value="${c.limit_cents === null ? '' : formatBRL(c.limit_cents).slice(3)}"
             class="w-24 rounded-lg border border-zinc-300 px-2 py-1 text-xs text-zinc-950 focus:outline-none focus:ring-2 focus:ring-zinc-950" />
    </label>`;
  if (c.status === null || c.remaining_cents === null) return input;

  const status = STATUS[c.status];
  const usage = c.usage_percent === null ? '' : `<span>${formatPercent(c.usage_percent)} usado</span>`;
  const remaining =
    c.remaining_cents < 0
      ? `passou ${formatBRL(-c.remaining_cents)}`
      : `restam ${formatBRL(c.remaining_cents)}`;
  return `${input}
    <span class="flex items-center gap-1.5 font-medium text-zinc-950">
      <span aria-hidden="true" class="w-4 h-4 rounded-full grid place-items-center text-[10px] font-bold"
            style="background: ${status.color}; color: ${status.ink}">${status.icon}</span>${status.label}
    </span>
    ${usage}<span>${remaining}</span>`;
}

export function categoriesView(categories: CategoryReport[]): string {
  if (categories.length === 0) return empty('Nenhuma despesa neste mês.');
  return categories
    .map(
      (c) => `
        <div>
          <div class="flex items-baseline justify-between gap-3 text-sm mb-1.5">
            <span class="font-medium truncate">${escapeHtml(c.category)}</span>
            <span class="shrink-0">${formatBRL(c.spent_cents)}
              <span class="text-xs text-zinc-500 ml-1">${formatPercent(c.weight_percent)}</span></span>
          </div>
          <div class="h-1.5 bg-zinc-100 rounded-full overflow-hidden">
            <div class="h-full bg-zinc-950 rounded-full" style="width: ${c.weight_percent}%"></div>
          </div>
          <div class="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-xs text-zinc-500">${limitView(c)}</div>
        </div>`,
    )
    .join('');
}

function rowDetail(row: Row): string {
  const date = row.date.split('-').reverse().join('/');
  if (row.type === 'INCOME') return date;
  if (row.recurring) return `${date} · Fixa · ${row.recurring === 'active' ? 'repete todo mês' : 'já encerrada'}`;
  return `${date} · ${row.is_fixed ? 'Fixa' : 'Variável'}`;
}

function rowButton(row: Row): string {
  const name = escapeHtml(row.category);
  const style = 'rounded-lg text-zinc-500 hover:text-zinc-950 hover:bg-zinc-200';
  return row.recurring
    ? `<button type="button" data-stop="${row.id}" title="Deixa de repetir deste mês em diante. Os meses anteriores continuam."
               aria-label="Encerrar ${name} a partir deste mês" class="w-16 py-2 text-xs ${style}">Encerrar</button>`
    : `<button type="button" data-remove="${row.id}" aria-label="Remover ${name}" class="w-16 py-2 ${style}">✕</button>`;
}

export function rowsView(rows: Row[]): string {
  if (rows.length === 0) {
    return empty('Nenhum lançamento neste mês. Adicione um acima ou use <strong>Dados demo</strong>.');
  }
  return rows
    .map((e) => {
      const income = e.type === 'INCOME';
      const badge = income ? 'bg-zinc-950 text-white' : 'bg-zinc-100 text-zinc-700';
      return `
        <div class="px-6 py-3.5 flex items-center gap-3 hover:bg-zinc-50">
          <span class="w-20 shrink-0 text-center text-[11px] font-medium py-1 rounded-md ${badge}">${income ? 'Receita' : 'Despesa'}</span>
          <div class="min-w-0 flex-1">
            <p class="text-sm font-medium truncate">${escapeHtml(e.category)}
              ${e.installment ? `<span class="text-[11px] font-mono text-zinc-500 ml-1">${e.installment}</span>` : ''}</p>
            <p class="text-xs text-zinc-500">${rowDetail(e)}</p>
          </div>
          <div class="text-right shrink-0">
            <p class="text-sm font-semibold tabular-nums">${income ? '+' : '−'} ${formatBRL(e.amount_cents)}</p>
            <p class="text-[11px] font-mono text-zinc-500">${e.amount_cents}¢</p>
          </div>
          ${rowButton(e)}
        </div>`;
    })
    .join('');
}
