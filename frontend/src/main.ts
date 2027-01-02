import '@fontsource-variable/inter';
import '@fontsource-variable/jetbrains-mono';
import './style.css';
import {
  addPurchase,
  addRecurring,
  clearLedger,
  endRecurring,
  fetchMonth,
  fetchStatus,
  previewPurchase,
  removeTransaction,
  resetDemo,
  setLimit,
  type Purchase,
  type TransactionType,
} from './api';
import { clearDataArea, setupDataArea } from './data';
import { formatBRL, formatMonth, parseBRLToCents, toIsoDate } from './format';
import { swap } from './motion';
import { invert } from './theme';
import {
  balanceView,
  categoriesView,
  historyView,
  insightsView,
  rowsView,
  suggestionsView,
} from './views';

function byId<T extends HTMLElement = HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`Elemento #${id} não encontrado`);
  return element as T;
}

const SUGGESTIONS: Record<TransactionType, string[]> = {
  EXPENSE: ['Mercado', 'Moradia', 'Transporte', 'Restaurantes', 'Lazer', 'Saúde', 'Educação', 'Viagem'],
  INCOME: ['Salário', 'Freelance'],
};

const formDialog = byId<HTMLDialogElement>('form-dialog');
const form = byId<HTMLFormElement>('transaction-form');
const categoryInput = byId<HTMLInputElement>('input-category');
const amountInput = byId<HTMLInputElement>('input-amount');
const countInput = byId<HTMLInputElement>('input-installments');
const dateInput = byId<HTMLInputElement>('input-date');
const fixedInput = byId<HTMLInputElement>('input-fixed');
const monthInput = byId<HTMLInputElement>('input-month');

let today = toIsoDate(new Date()); // AAAA-MM-DD; corrigido pelo Python ao iniciar
let selectedMonth = today.slice(0, 7); // AAAA-MM
let lastRender = 0;

const splitMonth = (month: string): [number, number] => [
  Number(month.slice(0, 4)),
  Number(month.slice(5)),
];

const messageOf = (error: unknown) => {
  const message = error instanceof Error ? error.message : String(error);
  return message.charAt(0).toUpperCase() + message.slice(1);
};

// --- Avisos ---

let toastTimer = 0;

function toast(message: string, isError = false): void {
  const element = byId('toast');
  element.textContent = message;
  element.classList.toggle('error', isError);
  element.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => element.classList.remove('visible'), isError ? 6000 : 2600);
}

// --- Painel ---

async function render(): Promise<void> {
  const current = ++lastRender;
  const shown = selectedMonth;
  const { report, rows } = await fetchMonth(shown);
  if (current !== lastRender) return; // uma atualização mais nova já começou

  const [year, month] = splitMonth(shown);
  const list = byId('transactions');
  const sameMonth = list.dataset.month === shown;
  const known = new Set([...list.querySelectorAll<HTMLElement>('[data-row]')].map((e) => e.dataset.row));

  monthInput.value = shown;
  byId('month-title').textContent = formatMonth(year, month, 'long');
  byId('btn-today').hidden = shown === today.slice(0, 7);
  swap(byId('balance'), balanceView(report, formatMonth(year, month, 'name')));
  swap(byId('history'), historyView(report));
  swap(byId('insights'), insightsView(report, new Date(year, month, 0).getDate()));
  swap(byId('categories'), categoriesView(report.categories));
  list.innerHTML = rowsView(rows, today);
  list.dataset.month = shown;
  byId('transaction-count').textContent = `${rows.length} ${rows.length === 1 ? 'item' : 'itens'}`;

  if (sameMonth) {
    for (const row of list.querySelectorAll<HTMLElement>('[data-row]')) {
      if (!known.has(row.dataset.row)) row.classList.add('new');
    }
  }
}

/** Executa a ação e recarrega o mês. Avisa o resultado na tela. */
async function run(action: () => unknown, success = ''): Promise<void> {
  try {
    await action();
    await render();
    if (success) toast(success);
  } catch (error) {
    toast(messageOf(error), true);
    render().catch(() => {}); // desfaz na tela o que não foi salvo
  }
}

function goTo(month: string): void {
  selectedMonth = month;
  void run(() => {});
}

function shiftMonth(offset: number): void {
  const [year, month] = splitMonth(selectedMonth);
  goTo(toIsoDate(new Date(year, month - 1 + offset, 1)).slice(0, 7));
}

byId('btn-previous').addEventListener('click', () => shiftMonth(-1));
byId('btn-next').addEventListener('click', () => shiftMonth(1));
byId('btn-today').addEventListener('click', () => goTo(today.slice(0, 7)));
byId('month-title').addEventListener('click', () => monthInput.showPicker());
monthInput.addEventListener('change', () => {
  if (monthInput.value) goTo(monthInput.value);
});

byId('history').addEventListener('click', (event) => {
  const month = (event.target as Element).closest<HTMLElement>('[data-month]')?.dataset.month;
  if (month) goTo(month);
});

byId('btn-math').addEventListener('click', (event) => {
  const shown = document.body.classList.toggle('show-math');
  (event.currentTarget as HTMLElement).setAttribute('aria-pressed', String(shown));
});

byId('transactions').addEventListener('click', (event) => {
  const button = (event.target as Element).closest<HTMLElement>('[data-remove], [data-stop]');
  if (!button) return;
  const { remove, stop } = button.dataset;
  void (remove
    ? run(() => removeTransaction(Number(remove)), 'Lançamento removido')
    : run(() => endRecurring(Number(stop), ...splitMonth(selectedMonth)), 'Despesa fixa encerrada'));
});

byId('categories').addEventListener('change', (event) => {
  const input = event.target as HTMLInputElement;
  const category = input.dataset.limit;
  if (category === undefined) return;
  const isEmpty = input.value.trim() === '';
  void run(
    () => setLimit(category, isEmpty ? null : parseBRLToCents(input.value)),
    isEmpty ? `Limite de ${category} removido` : `Limite de ${category} salvo`,
  );
});

const clearDialog = byId<HTMLDialogElement>('clear-dialog');
byId('btn-clear').addEventListener('click', () => clearDialog.showModal());
clearDialog.addEventListener('close', () => {
  if (clearDialog.returnValue === 'confirm') void run(clearLedger, 'Tudo apagado');
  clearDialog.returnValue = '';
});

// --- Tratamento de dados ---

const dataSwitch = byId<HTMLInputElement>('switch-data');

function showDataArea(shown: boolean): Promise<void> {
  dataSwitch.checked = shown;
  if (shown) {
    const describe = (id: string, month: string, prefix = '') => {
      const label = byId(id);
      label.textContent = prefix + formatMonth(...splitMonth(month), 'long');
      (label.parentElement as HTMLElement).dataset.month = month;
    };
    describe('export-month', selectedMonth);
    describe('export-until', today.slice(0, 7), 'até ');
  }
  return invert(shown, dataSwitch, () => {
    byId('dashboard').hidden = shown;
    byId('data-area').hidden = !shown;
    window.scrollTo({ top: 0 });
  });
}

dataSwitch.addEventListener('change', () => void showDataArea(dataSwitch.checked));

setupDataArea({
  onError: (error) => toast(messageOf(error), true),
  onImported: (month, count) => {
    selectedMonth = month;
    void showDataArea(false).then(() =>
      run(() => {}, count === 1 ? '1 lançamento enviado' : `${count} lançamentos enviados`),
    );
  },
});

// --- Nova transação ---

const selectedType = (): TransactionType =>
  new FormData(form).get('type') === 'INCOME' ? 'INCOME' : 'EXPENSE';

const isRecurring = () =>
  selectedType() === 'EXPENSE' && fixedInput.checked && Number(countInput.value) === 1;

function readPurchase(): Purchase {
  const cents = parseBRLToCents(amountInput.value);
  if (cents === 0) throw new Error('Informe um valor maior que zero.');
  if (!dateInput.value) throw new Error('Escolha uma data.');
  return {
    total_cents: cents,
    count: Number(countInput.value),
    type: selectedType(),
    category: categoryInput.value,
    purchase_date: dateInput.value,
  };
}

/** Receita não tem fixa/variável, e parcela já é fixa por natureza. */
function updateForm(): void {
  const type = selectedType();
  const installments = Number(countInput.value) > 1;
  byId('fixed-field').hidden = type === 'INCOME' || installments;
  const suggestions = byId('suggestions');
  if (suggestions.dataset.type !== type) {
    suggestions.dataset.type = type;
    suggestions.innerHTML = suggestionsView(SUGGESTIONS[type]);
  }
  for (const chip of suggestions.querySelectorAll<HTMLElement>('[data-category]')) {
    chip.setAttribute('aria-pressed', String(chip.dataset.category === categoryInput.value));
  }
  byId('form-error').textContent = '';
  void updatePreview();
}

let lastPreview = 0;

async function updatePreview(): Promise<void> {
  const current = ++lastPreview;
  const note = byId('form-note');
  if (isRecurring()) {
    note.textContent = 'Repete todo mês a partir desta data, até você encerrar.';
    return;
  }
  note.textContent = '';
  if (Number(countInput.value) < 2) return;
  try {
    // A categoria não muda as parcelas, mas o Python exige uma.
    const parts = await previewPurchase({ ...readPurchase(), category: categoryInput.value || '-' });
    const [first, second] = parts;
    const last = parts.at(-1);
    if (current !== lastPreview || !first || !second || !last) return;
    const values =
      first.amount_cents === second.amount_cents
        ? `${parts.length} de ${formatBRL(first.amount_cents)}`
        : `1ª de ${formatBRL(first.amount_cents)} e ${parts.length - 1} de ${formatBRL(second.amount_cents)}`;
    note.textContent = `${values}. Última em ${last.date.split('-').reverse().join('/')}.`;
  } catch {
    // Formulário incompleto: o erro aparece ao salvar.
  }
}

byId('btn-new').addEventListener('click', () => {
  form.reset();
  const inCurrentMonth = selectedMonth === today.slice(0, 7);
  dateInput.value = inCurrentMonth ? today : `${selectedMonth}-01`;
  updateForm();
  formDialog.showModal();
  amountInput.focus();
});

form.addEventListener('input', updateForm);

byId('suggestions').addEventListener('click', (event) => {
  const category = (event.target as Element).closest<HTMLElement>('[data-category]')?.dataset.category;
  if (!category) return;
  categoryInput.value = category;
  updateForm();
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = byId<HTMLButtonElement>('btn-submit');
  button.disabled = true; // um clique duplo não pode salvar duas vezes
  try {
    const purchase = readPurchase();
    if (!purchase.category.trim()) throw new Error('Escolha uma categoria.');
    const { total_cents: amount_cents, category, purchase_date: start_date } = purchase;
    await (isRecurring()
      ? addRecurring({ amount_cents, category, start_date })
      : addPurchase(purchase));
    selectedMonth = start_date.slice(0, 7);
    formDialog.close();
    void run(() => {}, purchase.type === 'INCOME' ? 'Receita adicionada' : 'Despesa adicionada');
  } catch (error) {
    byId('form-error').textContent = messageOf(error);
  } finally {
    button.disabled = false;
  }
});

for (const dialog of document.querySelectorAll('dialog')) {
  dialog.addEventListener('click', (event) => {
    const target = event.target as Element;
    if (target === dialog || target.closest('[data-close]')) dialog.close();
  });
}

// --- Início ---

/** A página pode abrir antes de o Python terminar de iniciar. */
async function waitForApi(attempts = 20): Promise<string> {
  try {
    return (await fetchStatus()).today;
  } catch (error) {
    if (attempts === 0) throw error;
    await new Promise((resolve) => setTimeout(resolve, 250));
    return waitForApi(attempts - 1);
  }
}

void run(async () => {
  today = await waitForApi();
  selectedMonth = today.slice(0, 7);
}).then(async () => {
  document.body.classList.add('ready');
  const demo = import.meta.env.MODE === 'demo';
  byId('btn-sample').hidden = !demo; // o exemplo não deve se misturar aos dados de verdade
  if (demo && new URLSearchParams(location.search).has('roteiro')) {
    const { prepareTour } = await import('./tour');
    prepareTour(() => {
      formDialog.close();
      clearDataArea();
      if (dataSwitch.checked) void showDataArea(false);
      selectedMonth = today.slice(0, 7);
      return run(resetDemo);
    });
  }
});
