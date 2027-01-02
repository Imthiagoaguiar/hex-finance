import type { BudgetStatus, CategoryReport, MonthlyReport, Row } from './api';
import { escapeHtml, formatBRL, formatDay, formatMonth, formatPercent } from './format';
import { categoryIcon, icons } from './icons';

const STATUS: Record<BudgetStatus, { icon: string; label: string }> = {
  OK: { icon: '✓', label: 'Dentro do limite' },
  ALERTA: { icon: '!', label: 'Perto do limite' },
  ESTOURADO: { icon: '✕', label: 'Limite estourado' },
};

const money = (key: string, cents: number) =>
  `<span data-key="${key}" data-cents="${cents}">${formatBRL(cents)}</span>`;

/** Barra que ocupa `percent` do espaço; cresce com animação. */
const bar = (key: string, percent: number, className = '') => {
  const size = Math.min(Math.max(percent, 0), 100);
  return `<div class="bar ${className}" data-key="${key}" data-size="${size}" style="--size: ${size}"></div>`;
};

/** Conta em centavos, visível só com o botão "Ver contas" ligado. */
const math = (text: string) => `<p class="math">${text}</p>`;

export function balanceView(r: MonthlyReport, monthName: string): string {
  const savings = r.savings_rate_percent;
  return `
    <p class="label">Saldo de ${monthName}</p>
    <p class="hero">${money('balance', r.balance_cents)}</p>
    ${math(`${r.income_cents} − ${r.expenses_cents} = ${r.balance_cents}`)}
    <div class="savings">
      <div class="track">${bar('savings', savings ?? 0)}</div>
      <p>${
        savings === null
          ? 'Sem receitas neste mês'
          : savings < 0
            ? `Gastou ${formatPercent(-savings)} além das receitas`
            : `Guardou <strong>${formatPercent(savings)}</strong> do que recebeu`
      }</p>
      ${savings === null ? '' : math(`${r.balance_cents} ÷ ${r.income_cents} × 100`)}
    </div>
    <dl class="flows">
      <div><dt>${icons.income}Receitas</dt><dd>${money('income', r.income_cents)}</dd></div>
      <div><dt>${icons.expense}Despesas</dt><dd>${money('expenses', r.expenses_cents)}</dd></div>
    </dl>`;
}

export function historyView({ history, average_cents: average }: MonthlyReport): string {
  const max = Math.max(...history.map((m) => m.expenses_cents), 1);
  const columns = history
    .map((m, index) => {
      const key = `${m.year}-${String(m.month).padStart(2, '0')}`;
      const selected = index === history.length - 1;
      const name = formatMonth(m.year, m.month, 'long');
      return `
        <button type="button" class="column" data-month="${key}" ${selected ? 'aria-current="true"' : ''}
                aria-label="${name}: ${formatBRL(m.expenses_cents)}">
          <span class="plot">
            ${bar(key, (m.expenses_cents / max) * 100, 'vertical')}
            <span class="tooltip"><strong>${formatBRL(m.expenses_cents)}</strong>${name}</span>
          </span>
          <span class="month">${formatMonth(m.year, m.month, 'short')}</span>
          <span class="value">${Math.round(m.expenses_cents / 100).toLocaleString('pt-BR')}</span>
        </button>`;
    })
    .join('');
  const line =
    average === null ? '' : `<div class="average" style="--size: ${(average / max) * 100}"></div>`;
  return `
    <header>
      <h2>Despesas por mês</h2>
      <p class="legend">${average === null ? 'Ainda não há meses fechados para a média' : `<i></i>Média dos meses fechados <strong>${formatBRL(average)}</strong>`}</p>
    </header>
    <div class="columns">${columns}${line}</div>`;
}

function projectionCard(r: MonthlyReport, daysInMonth: number): string {
  const p = r.projection;
  if (p === null) {
    return `<h2>Previsão para o fim do mês</h2><p class="figure">—</p><p class="note">Disponível só no mês atual</p>`;
  }
  const share = p.projected_cents === 0 ? 0 : (r.expenses_cents / p.projected_cents) * 100;
  return `
    <h2>Previsão para o fim do mês</h2>
    <p class="figure">${money('projection', p.projected_cents)}</p>
    <div class="track">${bar('projection-share', share)}</div>
    <p class="note">${formatBRL(r.expenses_cents)} já lançados, mais o ritmo dos gastos variáveis</p>
    ${math(`${p.committed_cents} + ${p.variable_until_today_cents} ÷ ${p.day} × ${daysInMonth} dias`)}`;
}

function changeCard({ comparison: c }: MonthlyReport): string {
  const title = '<h2>Em relação ao mês anterior</h2>';
  if (c === null) return `${title}<p class="figure">—</p><p class="note">O mês ainda não começou</p>`;
  const period = c.until_day === null ? 'Mês inteiro contra mês inteiro' : `Até o dia ${c.until_day}, contra o mesmo período`;
  if (c.change_percent === null) {
    return `${title}<p class="figure">—</p><p class="note">Sem despesas no período anterior</p>`;
  }
  const difference = c.current_cents - c.previous_cents;
  const summary =
    difference === 0
      ? 'Mesmo valor'
      : `${formatBRL(Math.abs(difference))} a ${difference < 0 ? 'menos' : 'mais'}`;
  return `
    ${title}
    <p class="figure">${formatPercent(c.change_percent, true)}</p>
    <p class="note"><strong>${summary}</strong><br>${period}</p>
    ${math(`(${c.current_cents} − ${c.previous_cents}) ÷ ${c.previous_cents} × 100`)}`;
}

function fixedCard(r: MonthlyReport): string {
  const share = r.expenses_cents === 0 ? 0 : (r.fixed_expenses_cents / r.expenses_cents) * 100;
  return `
    <h2>Fixas e variáveis</h2>
    <div class="track ${r.expenses_cents === 0 ? '' : 'split'}">${bar('fixed', share)}</div>
    <dl class="split-legend">
      <div><dt><i class="fixed"></i>Fixas e parcelas</dt><dd>${money('fixed-cents', r.fixed_expenses_cents)}</dd></div>
      <div><dt><i></i>Variáveis</dt><dd>${money('variable-cents', r.variable_expenses_cents)}</dd></div>
    </dl>
    ${math(`${r.fixed_expenses_cents} + ${r.variable_expenses_cents} = ${r.expenses_cents}`)}`;
}

export function insightsView(r: MonthlyReport, daysInMonth: number): string {
  return [projectionCard(r, daysInMonth), changeCard(r), fixedCard(r)]
    .map((content) => `<section class="card">${content}</section>`)
    .join('');
}

function limitView(c: CategoryReport): string {
  const name = escapeHtml(c.category);
  const input = `
    <label class="limit">Limite R$
      <input data-limit="${name}" inputmode="decimal" placeholder="definir" aria-label="Limite de ${name}"
             value="${c.limit_cents === null ? '' : formatBRL(c.limit_cents).slice(3)}" />
    </label>`;
  if (c.status === null || c.remaining_cents === null) return input;
  const { icon, label } = STATUS[c.status];
  const remaining =
    c.remaining_cents < 0
      ? `passou ${formatBRL(-c.remaining_cents)}`
      : `restam ${formatBRL(c.remaining_cents)}`;
  const usage = c.usage_percent === null ? '' : `${formatPercent(c.usage_percent)} usado, `;
  return `${input}<span class="status ${c.status.toLowerCase()}" title="${label}"><i aria-hidden="true">${icon}</i><span>${usage}${remaining}</span></span>`;
}

export function categoriesView(categories: CategoryReport[]): string {
  if (categories.length === 0) return '<p class="empty">Nenhuma despesa neste mês.</p>';
  return categories
    .map((c) => {
      const name = escapeHtml(c.category);
      return `
        <li class="category">
          <span class="icon">${categoryIcon(c.category)}</span>
          <div>
            <p class="line"><span class="name">${name}</span><span class="amount">${formatBRL(c.spent_cents)}</span></p>
            <div class="track">${bar(`category-${name.toLowerCase()}`, c.weight_percent)}</div>
            <p class="line small">${limitView(c)}<span class="weight">${formatPercent(c.weight_percent)}</span></p>
          </div>
        </li>`;
    })
    .join('');
}

function rowTags(row: Row, today: string): string {
  const tags: string[] = [];
  if (row.recurring) tags.push(`${icons.repeat}${row.recurring === 'active' ? 'Todo mês' : 'Encerrada'}`);
  if (row.installment) tags.push(`Parcela ${row.installment}`);
  if (row.date > today) tags.push('Agendada');
  return tags.map((tag) => `<span class="tag">${tag}</span>`).join('');
}

function rowView(row: Row, today: string): string {
  const name = escapeHtml(row.category);
  const income = row.type === 'INCOME';
  const key = `${row.recurring ? 'recurring' : 'transaction'}-${row.id}`;
  const action = row.recurring
    ? `<button type="button" class="ghost" data-stop="${row.id}" aria-label="Encerrar ${name} a partir deste mês"
               title="Deixa de repetir deste mês em diante. Os meses anteriores continuam.">Encerrar</button>`
    : `<button type="button" class="ghost" data-remove="${row.id}" aria-label="Remover ${name}" title="Remover">${icons.trash}</button>`;
  return `
    <li class="row" data-row="${key}">
      <span class="icon">${categoryIcon(row.category)}</span>
      <span class="title"><span class="name">${name}</span>
        <span class="date">${row.date === today ? 'Hoje' : formatDay(row.date)}</span></span>
      <span class="tags">${rowTags(row, today)}</span>
      ${action}
      <span class="amount ${income ? 'income' : ''}">${income ? '+' : '−'} ${formatBRL(row.amount_cents)}
        <span class="math">${row.amount_cents}¢</span></span>
    </li>`;
}

export function rowsView(rows: Row[], today: string): string {
  if (rows.length === 0) {
    return '<li class="empty">Nenhum lançamento neste mês.<br>Use <strong>Nova transação</strong> para começar.</li>';
  }
  return rows.map((row) => rowView(row, today)).join('');
}

export function suggestionsView(categories: string[]): string {
  return categories
    .map((name) => `<button type="button" class="chip" data-category="${name}">${categoryIcon(name)}${name}</button>`)
    .join('');
}
