// Roteiro automático para gravar a tela: "npm run video".
// Um cursor desenhado usa a página de verdade, clicando e digitando nela.

const CURSOR = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 2.5l14.5 10.6-6.7 1-3.6 6z" fill="#0b0d12" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`;

class Stopped extends Error {}

let stage: HTMLElement;
let cursor: HTMLElement;
let ripple: HTMLElement;
let captionBox: HTMLElement;
let position = { x: 0, y: 0 };
let hovered: Element | null = null;
let showCaptions = true;
let playing = false;
let stopRequested = false;

/** Mostra o convite e espera a tecla Espaço. `reset` devolve os dados e a tela ao início. */
export function prepareTour(reset: () => Promise<void>): void {
  stage = document.createElement('div');
  stage.id = 'tour';
  stage.popover = 'manual'; // fica acima de tudo, inclusive das janelas
  stage.innerHTML = `
    <div class="ripple"></div>
    <div class="caption"></div>
    <div class="cursor">${CURSOR}</div>
    <div class="ready-card">
      <h2>Tudo pronto para gravar</h2>
      <p>Comece a gravação e aperte <kbd>Espaço</kbd>.<br>Aperte de novo no final para repetir.</p>
      <p><kbd>L</kbd> liga e desliga as legendas &nbsp; <kbd>Esc</kbd> interrompe</p>
    </div>`;
  document.body.append(stage);
  cursor = find('.cursor', stage);
  ripple = find('.ripple', stage);
  captionBox = find('.caption', stage);
  cursor.hidden = true;
  stage.showPopover();

  document.addEventListener(
    'keydown',
    (event) => {
      const key = event.key.toLowerCase();
      if (key === 'escape' && playing) {
        event.preventDefault();
        stopRequested = true;
      } else if (key === 'l' && !isTyping(event)) {
        showCaptions = !showCaptions;
        if (!showCaptions) captionBox.textContent = '';
        captionBox.hidden = !showCaptions;
      } else if (key === ' ' && !playing && !isTyping(event)) {
        event.preventDefault();
        void play(reset);
      }
    },
    { capture: true },
  );
}

/** Fora do roteiro, as teclas digitadas em um campo são do usuário. */
const isTyping = (event: KeyboardEvent) =>
  !playing && event.target instanceof HTMLInputElement && !stage.matches(':popover-open');

async function play(reset: () => Promise<void>): Promise<void> {
  playing = true;
  stopRequested = false;
  (document.activeElement as HTMLElement | null)?.blur();
  stage.querySelector('.ready-card')?.remove();
  document.body.classList.add('touring');
  document.body.classList.remove('show-math');
  find('#btn-math').setAttribute('aria-pressed', 'false');
  bringToFront();
  window.scrollTo({ top: 0 });

  try {
    await reset();
    position = { x: innerWidth * 0.5, y: innerHeight * 0.62 };
    for (const animation of cursor.getAnimations()) animation.cancel(); // da gravação anterior
    cursor.style.transform = `translate(${position.x}px, ${position.y}px)`;
    cursor.hidden = false;
    await pause(1200);
    await script();
  } catch (error) {
    if (!(error instanceof Stopped)) {
      console.error(error);
      find('#toast').textContent = 'O roteiro parou. Aperte Espaço para repetir.';
      find('#toast').classList.add('visible', 'error');
    }
  } finally {
    for (const dialog of document.querySelectorAll('dialog')) dialog.close();
    setHovered(null);
    captionBox.textContent = '';
    cursor.hidden = true;
    stage.hidePopover(); // devolve a página ao mouse de verdade
    document.body.classList.remove('touring');
    playing = false;
  }
}

// --- O roteiro: mude os textos, a ordem e as pausas aqui ---

async function script(): Promise<void> {
  await caption('Suas finanças do mês em uma tela');
  await moveTo(find('.hero'));
  await pause(1600);
  for (const column of findAll('.column').slice(1)) {
    await moveTo(column.querySelector('.plot') ?? column, 380);
    await pause(260);
  }

  await caption('Clique em um mês para ver como ele fechou');
  await click(findAll('.column').at(-2));
  await waitFor(() => !find('#btn-today').hidden);
  await pause(2200);
  await click(find('#btn-today'));
  await waitFor(() => find('#btn-today').hidden);
  await pause(900);

  await openForm('Uma compra de R$\u00a01.000 em 3 parcelas');
  await type(find('#input-amount'), '1.000,00');
  await click(find('[data-category="Viagem"]'));
  await type(find('#input-installments'), '3');
  await waitFor(() => find('#form-note').textContent !== '');
  await caption('O centavo que sobra vai para a primeira parcela');
  await moveTo(find('#form-note'));
  await pause(2600);
  await submitForm();
  await showNewRow();
  await caption('Neste mês entra só a primeira parcela');
  await pause(2400);

  await openForm('Despesa fixa: você lança uma vez e ela se repete');
  await type(find('#input-amount'), '99,90');
  await type(find('#input-category'), 'Academia');
  await click(find('#input-fixed + span'));
  await pause(1400);
  await submitForm();
  await showNewRow();
  await pause(1600);

  await caption('No mês seguinte, tudo já está lá');
  await click(find('#btn-next'));
  await waitFor(() => !find('#btn-today').hidden);
  await pause(600);
  await moveTo(rowOf('Academia'));
  await pause(1500);
  await moveTo(rowOf('Viagem'));
  await pause(1500);
  await click(find('#btn-today'));
  await waitFor(() => find('#btn-today').hidden);

  await caption('Limites avisam antes de o dinheiro acabar');
  const limit = () => find<HTMLInputElement>('[data-limit="Mercado"]');
  await scrollToShow(limit());
  await pause(900);
  await type(limit(), '600,00');
  limit().dispatchEvent(new Event('change', { bubbles: true }));
  await waitFor(() => limit().closest('.category')?.querySelector('.estourado') != null);
  await moveTo(find('.estourado', limit().closest<HTMLElement>('.category') ?? document));
  await pause(2400);

  await caption('E cada número mostra a conta por trás dele');
  await scrollTo(0);
  await click(find('#btn-math'));
  await pause(900);
  for (const formula of findAll('#balance .math, #insights .math')) {
    await moveTo(formula, 520);
    await pause(700);
  }
  await pause(900);
  await click(find('#btn-math'));

  await dataChapter();

  await caption('HexLedger: cálculos em Python puro, com arquitetura hexagonal');
  await moveTo(find('.brand'));
  await pause(3600);
  await caption('');
  await pause(1500);
}

async function dataChapter(): Promise<void> {
  const switchButton = find<HTMLInputElement>('#switch-data');
  await caption('Uma chave abre a área de tratamento de dados');
  await click(switchButton);
  await waitFor(() => !find('#data-area').hidden);
  await pause(2000);

  await caption('Entra uma planilha bagunçada do Excel');
  await click(find('#btn-sample'));
  await waitFor(() => !find('#data-result').hidden);
  await moveTo(find('#data-result td.col-description'));
  await waitFor(() => find('#data-result').classList.contains('cleaned'));
  await caption('Datas, valores e categorias são corrigidos linha a linha');
  await pause(2800);

  await caption('O que parece repetido fica desmarcado para você conferir');
  await moveTo(find('td.warning .tag'));
  await pause(2400);
  await caption('E o que não dá para ler aparece com o motivo');
  await moveTo(find('.rejected .reason'));
  await pause(2400);

  await caption('Baixe em CSV, pronto para o Excel');
  await scrollTo(0);
  await moveTo(find('[data-action="download"]')); // sem clicar, para não encher a pasta de downloads
  await pause(2000);
  await caption('Ou envie direto para o painel');
  await click(find('[data-action="import"]'));
  await waitFor(() => !find('#dashboard').hidden && !switchButton.checked);
  await waitFor(() => document.querySelector('.row.new') !== null);
  await pause(3000);
}

/** Com a janela aberta a legenda fica ao lado dela, então só aparece depois de abrir. */
async function openForm(text: string): Promise<void> {
  await caption('');
  await click(find('#btn-new'));
  bringToFront(); // a janela que abriu cobriria o cursor
  await caption(text);
  await pause(500);
}

async function submitForm(): Promise<void> {
  await caption('');
  await click(find('#btn-submit'));
  await waitFor(() => !find<HTMLDialogElement>('#form-dialog').open);
}

async function showNewRow(): Promise<void> {
  await waitFor(() => document.querySelector('.row.new') !== null);
  await moveTo(find('.row.new'));
}

// --- Ações ---

function find<T extends HTMLElement = HTMLElement>(selector: string, root: ParentNode = document): T {
  const element = root.querySelector<T>(selector);
  if (!element) throw new Error(`Roteiro: não encontrei ${selector}`);
  return element;
}

const findAll = (selector: string) => [...document.querySelectorAll<HTMLElement>(selector)];

const rowOf = (category: string) =>
  findAll('.row').find((row) => row.querySelector('.name')?.textContent === category);

function bringToFront(): void {
  if (stage.matches(':popover-open')) stage.hidePopover();
  stage.showPopover();
}

async function pause(ms: number): Promise<void> {
  const end = performance.now() + ms;
  do {
    if (stopRequested) throw new Stopped();
    await new Promise((resolve) => setTimeout(resolve, Math.min(50, Math.max(end - performance.now(), 0))));
  } while (performance.now() < end);
}

async function waitFor(condition: () => unknown): Promise<void> {
  const limit = performance.now() + 5000;
  while (!condition()) {
    if (performance.now() > limit) throw new Error('Roteiro: a página demorou para responder');
    await pause(30);
  }
}

async function caption(text: string): Promise<void> {
  const fade = (from: number, to: number) =>
    captionBox.animate({ opacity: [from, to] }, { duration: 220, fill: 'forwards' }).finished;
  if (captionBox.textContent) await fade(1, 0);
  captionBox.textContent = showCaptions ? text : '';
  if (captionBox.textContent) await fade(0, 1);
}

async function scrollTo(top: number): Promise<void> {
  const from = scrollY;
  const to = Math.min(Math.max(top, 0), document.documentElement.scrollHeight - innerHeight);
  if (Math.abs(to - from) < 4) return;
  const start = performance.now();
  for (let progress = 0; progress < 1; ) {
    await new Promise(requestAnimationFrame);
    if (stopRequested) throw new Stopped();
    progress = Math.min((performance.now() - start) / 800, 1);
    const eased = progress < 0.5 ? 2 * progress ** 2 : 1 - (2 - 2 * progress) ** 2 / 2;
    window.scrollTo({ top: from + (to - from) * eased });
  }
}

/** Rola só se o elemento estiver fora da área livre, entre o cabeçalho e a legenda. */
async function scrollToShow(element: Element): Promise<void> {
  if (element.closest('.topbar')) return;
  if (element.closest('dialog')) {
    element.scrollIntoView({ block: 'nearest' });
    return;
  }
  const { top, bottom } = element.getBoundingClientRect();
  if (top < 90 || bottom > innerHeight - 130) await scrollTo(scrollY + top - innerHeight * 0.4);
}

async function moveTo(element: Element | undefined, duration?: number): Promise<void> {
  if (!element) throw new Error('Roteiro: elemento não encontrado');
  await scrollToShow(element);
  const box = element.getBoundingClientRect();
  const target = { x: box.left + Math.min(box.width / 2, 260), y: box.top + box.height / 2 };
  const distance = Math.hypot(target.x - position.x, target.y - position.y);
  setHovered(null);
  await cursor.animate(
    [position, target].map(({ x, y }) => ({ transform: `translate(${x}px, ${y}px)` })),
    { duration: duration ?? Math.min(450 + distance * 0.7, 1000), easing: 'cubic-bezier(0.45, 0, 0.15, 1)', fill: 'forwards' },
  ).finished;
  position = target;
  setHovered(element.closest('.column, button'));
  if (stopRequested) throw new Stopped();
}

/** O mouse de verdade está escondido, então o :hover precisa ser simulado. */
function setHovered(element: Element | null): void {
  hovered?.classList.remove('hovered');
  hovered = element;
  hovered?.classList.add('hovered');
}

async function click(element: HTMLElement | undefined): Promise<void> {
  await moveTo(element);
  await pause(140);
  ripple.style.left = `${position.x}px`;
  ripple.style.top = `${position.y}px`;
  ripple.animate({ opacity: [0.45, 0], scale: [0.3, 1.5] }, { duration: 450, easing: 'ease-out' });
  element?.click();
  await pause(260);
}

async function type(input: HTMLElement, text: string): Promise<void> {
  if (!(input instanceof HTMLInputElement)) throw new Error('Roteiro: não é um campo de texto');
  await click(input);
  input.focus();
  input.value = '';
  for (const character of text) {
    input.value += character;
    input.dispatchEvent(new Event('input', { bubbles: true }));
    await pause(85 + Math.random() * 60);
  }
  await pause(350);
}
