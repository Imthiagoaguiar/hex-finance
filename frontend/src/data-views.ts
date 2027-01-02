import type { CleanField, CleanResult, CleanRow } from './api';
import { escapeHtml, formatBRL } from './format';
import { categoryIcon } from './icons';

const MAX_SHOWN_ROWS = 500; // uma tabela maior deixaria a página lenta

const COLUMNS: [CleanField, string][] = [
  ['date', 'Data'],
  ['description', 'Descrição'],
  ['category', 'Categoria'],
  ['type', 'Tipo'],
  ['amount', 'Valor'],
];

const FIXES: Record<CleanField, [one: string, many: string]> = {
  date: ['data padronizada', 'datas padronizadas'],
  amount: ['valor convertido', 'valores convertidos'],
  category: ['categoria ajustada', 'categorias ajustadas'],
  description: ['descrição corrigida', 'descrições corrigidas'],
  type: ['tipo identificado', 'tipos identificados'],
};

const plural = (count: number, one: string, many: string) => (count === 1 ? one : many);

function cleanValue(row: CleanRow, field: CleanField): string {
  switch (field) {
    case 'date':
      return row.date.split('-').reverse().join('/');
    case 'description':
      return escapeHtml(row.description) || '—';
    case 'category':
      return `${categoryIcon(row.category)}${escapeHtml(row.category)}`;
    case 'type':
      return row.type === 'INCOME' ? 'Receita' : 'Despesa';
    case 'amount':
      return `${row.type === 'INCOME' ? '+' : '−'} ${formatBRL(row.amount_cents)}`;
  }
}

/** As duas versões ocupam o mesmo lugar; a classe "cleaned" troca qual aparece. */
function cellView(row: CleanRow, field: CleanField): string {
  const before = escapeHtml(row.original[field] ?? '');
  const income = field === 'amount' && row.type === 'INCOME' ? 'income' : '';
  return `
    <td class="col-${field} ${row.changed.includes(field) ? 'changed' : ''}"><div>
      <span class="before">${before || '<i>vazio</i>'}</span>
      <span class="after ${income}">${cleanValue(row, field)}</span>
    </div></td>`;
}

function rowView(row: CleanRow, index: number): string {
  const label = `Usar a linha ${row.line}`;
  return `
    <tr class="${row.warning ? 'off' : ''}" style="--i: ${Math.min(index, 24)}">
      <td class="pick"><input type="checkbox" data-line="${row.line}" aria-label="${label}" ${row.warning ? '' : 'checked'} /></td>
      <td class="number">${row.line}</td>
      ${COLUMNS.map(([field]) => cellView(row, field)).join('')}
      <td class="warning">${row.warning ? `<span class="tag">${row.warning}</span>` : ''}</td>
    </tr>`;
}

function rejectedView({ rejected }: CleanResult): string {
  if (rejected.length === 0) return '';
  const items = rejected
    .slice(0, MAX_SHOWN_ROWS)
    .map(
      (row) => `
        <li><span class="number">Linha ${row.line}</span>
          <span class="reason">${escapeHtml(row.reason)}</span>
          <span class="source">${COLUMNS.map(([field]) => escapeHtml(row.original[field] ?? '')).filter(Boolean).join(' · ')}</span></li>`,
    )
    .join('');
  return `<section class="card rejected"><header><h2>Não aproveitadas</h2><p class="legend">Corrija na planilha e envie de novo</p></header><ul>${items}</ul></section>`;
}

export function dataResultView(name: string, result: CleanResult): string {
  const { rows, rejected, fixes } = result;
  const flagged = rows.filter((row) => row.warning).length;
  const counters: [number, string][] = [
    [rows.length + rejected.length, 'linhas lidas'],
    [rows.length - flagged, 'prontas para usar'],
    [flagged, plural(flagged, 'possível repetida', 'possíveis repetidas')],
    [rejected.length, plural(rejected.length, 'não aproveitada', 'não aproveitadas')],
  ];
  const fixList = (Object.keys(FIXES) as CleanField[])
    .filter((field) => fixes[field])
    .map((field) => {
      const count = fixes[field] ?? 0;
      return `<li><strong>${count}</strong> ${plural(count, ...FIXES[field])}</li>`;
    })
    .join('');
  const hidden = rows.length - MAX_SHOWN_ROWS;

  return `
    <header class="result-header">
      <div><p class="legend">Planilha tratada</p><h2>${escapeHtml(name)}</h2></div>
      <div class="result-actions">
        <button type="button" class="secondary" data-action="discard">Outra planilha</button>
        <button type="button" class="secondary" data-action="download" data-needs-rows>Baixar CSV</button>
        <button type="button" class="primary" data-action="import" data-needs-rows>Enviar <span data-selected></span> para o painel</button>
      </div>
    </header>
    <dl class="counters card">
      ${counters.map(([count, label]) => `<div><dd>${count}</dd><dt>${label}</dt></div>`).join('')}
    </dl>
    <section class="card table-card">
      <header>
        <ul class="fixes">${fixList || '<li>Nada precisou de ajuste</li>'}</ul>
        <fieldset class="segments">
          <legend class="sr-only">Versão da planilha</legend>
          <label><input type="radio" name="stage" value="before" checked /><span>Antes</span></label>
          <label><input type="radio" name="stage" value="after" /><span>Depois</span></label>
        </fieldset>
      </header>
      <div class="table-scroll"><table>
        <thead><tr><th><span class="sr-only">Usar</span></th><th class="number">Linha</th>
          ${COLUMNS.map(([field, title]) => `<th class="col-${field}">${title}</th>`).join('')}<th><span class="sr-only">Aviso</span></th></tr></thead>
        <tbody>${rows.slice(0, MAX_SHOWN_ROWS).map(rowView).join('')}</tbody>
      </table></div>
      ${hidden > 0 ? `<p class="legend more">Mais ${hidden} linhas não aparecem aqui, mas entram no CSV e no envio.</p>` : ''}
    </section>
    ${rejectedView(result)}`;
}
