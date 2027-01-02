// Área de tratamento de dados: lê uma planilha, mostra o antes e o depois e entrega o resultado.

import { cleanSpreadsheet, exportCsv, importRows, rowsToCsv, type CleanResult, type CleanRow } from './api';
import { dataResultView } from './data-views';

interface Options {
  /** Recebe o mês (AAAA-MM) mais recente entre os lançamentos enviados. */
  onImported: (month: string, count: number) => void;
  onError: (error: unknown) => void;
}

interface Loaded {
  name: string;
  result: CleanResult;
  selected: Set<number>; // números das linhas marcadas
}

const byId = (id: string) => document.getElementById(id) as HTMLElement;
const fileInput = byId('input-file') as HTMLInputElement;
const resultBox = byId('data-result');
const dropCard = byId('drop-card');

let options: Options;
let loaded: Loaded | null = null;
let busy = false;

export function setupDataArea(given: Options): void {
  options = given;

  byId('btn-file').addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0];
    fileInput.value = ''; // permite escolher o mesmo arquivo de novo
    if (file) void once(() => load(file, file.name));
  });
  byId('btn-sample').addEventListener('click', () =>
    once(async () => load(await (await fetch('/exemplo.xlsx')).blob(), 'exemplo.xlsx')),
  );

  // Soltar em qualquer ponto da área vale, e o navegador nunca abre o arquivo no lugar da página.
  document.addEventListener('dragover', (event) => {
    event.preventDefault();
    dropCard.classList.add('dragging');
  });
  document.addEventListener('dragleave', (event) => {
    if (!event.relatedTarget) dropCard.classList.remove('dragging');
  });
  document.addEventListener('drop', (event) => {
    event.preventDefault();
    dropCard.classList.remove('dragging');
    const file = event.dataTransfer?.files[0];
    if (file && !byId('data-area').hidden) void once(() => load(file, file.name));
  });

  for (const button of document.querySelectorAll<HTMLElement>('[data-export]')) {
    button.addEventListener('click', () =>
      once(async () => {
        const scope = button.dataset.export as 'month' | 'until';
        const month = button.dataset.month ?? '';
        const { content, count } = await exportCsv(scope, month);
        if (count === 0) throw new Error('Não há lançamentos para exportar.');
        download(content, scope === 'month' ? `hexledger-${month}.csv` : `hexledger-ate-${month}.csv`);
      }),
    );
  }

  resultBox.addEventListener('change', (event) => {
    const input = event.target as HTMLInputElement;
    if (!loaded) return;
    if (input.name === 'stage') {
      resultBox.classList.toggle('cleaned', input.value === 'after');
    } else if (input.dataset.line) {
      const line = Number(input.dataset.line);
      if (input.checked) loaded.selected.add(line);
      else loaded.selected.delete(line);
      input.closest('tr')?.classList.toggle('off', !input.checked);
      updateSelection();
    }
  });

  resultBox.addEventListener('click', (event) => {
    const action = (event.target as Element).closest<HTMLElement>('[data-action]')?.dataset.action;
    if (action === 'discard') clearDataArea();
    if (action === 'download') void once(downloadClean);
    if (action === 'import') void once(sendToDashboard);
  });
}

/** Volta para a escolha do arquivo. */
export function clearDataArea(): void {
  loaded = null;
  resultBox.hidden = true;
  resultBox.innerHTML = '';
  byId('data-start').hidden = false;
}

/** Ignora cliques repetidos enquanto uma ação não termina. */
async function once(action: () => Promise<void>): Promise<void> {
  if (busy) return;
  busy = true;
  try {
    await action();
  } catch (error) {
    options.onError(error);
  } finally {
    busy = false;
  }
}

async function load(file: Blob, name: string): Promise<void> {
  if (file.size === 0) throw new Error('O arquivo está vazio.');
  const result = await cleanSpreadsheet(await toBase64(file));
  // O que parece repetido começa desmarcado: a decisão é de quem usa.
  const selected = new Set(result.rows.filter((row) => !row.warning).map((row) => row.line));
  loaded = { name, result, selected };
  resultBox.classList.remove('cleaned');
  resultBox.innerHTML = dataResultView(name, result);
  resultBox.hidden = false;
  byId('data-start').hidden = true;
  window.scrollTo({ top: 0 });
  updateSelection();
  // Mostra a planilha como veio e só então a versão tratada.
  setTimeout(() => {
    if (loaded?.result === result) showCleaned();
  }, 1500);
}

function showCleaned(): void {
  resultBox.classList.add('cleaned');
  const after = resultBox.querySelector<HTMLInputElement>('[name="stage"][value="after"]');
  if (after) after.checked = true;
}

const selectedRows = (): CleanRow[] =>
  loaded ? loaded.result.rows.filter((row) => loaded?.selected.has(row.line)) : [];

function updateSelection(): void {
  const count = selectedRows().length;
  for (const button of resultBox.querySelectorAll<HTMLButtonElement>('[data-needs-rows]')) {
    button.disabled = count === 0;
  }
  const label = resultBox.querySelector('[data-selected]');
  if (label) label.textContent = String(count);
}

async function downloadClean(): Promise<void> {
  if (!loaded) return;
  const name = loaded.name.replace(/\.[^.]+$/, '');
  const { content } = await rowsToCsv(selectedRows());
  download(content, `${name}-tratado.csv`);
}

async function sendToDashboard(): Promise<void> {
  const rows = selectedRows();
  const month = rows.map((row) => row.date.slice(0, 7)).sort().at(-1);
  if (!month) return;
  await importRows(rows);
  clearDataArea(); // não deixa enviar a mesma planilha duas vezes
  options.onImported(month, rows.length);
}

function download(content: string, name: string): void {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

function toBase64(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '');
    reader.onerror = () => reject(new Error('Não consegui abrir o arquivo.'));
    reader.readAsDataURL(file);
  });
}

