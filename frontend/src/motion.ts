import { formatBRL } from './format';

const DURATION = 600;
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

/**
 * Troca o conteúdo e anima a partir do que estava na tela:
 * [data-cents] conta até o novo valor e [data-size] (em %) cresce até o novo tamanho.
 * O data-key liga o elemento antigo ao novo.
 */
export function swap(container: HTMLElement, html: string): void {
  const before = read(container);
  container.innerHTML = html;
  if (reducedMotion.matches) return;

  for (const element of animated(container)) {
    const from = before.get(element.dataset.key ?? '') ?? 0;
    if (element.dataset.cents !== undefined) {
      countUp(element, from, Number(element.dataset.cents));
    } else {
      const target = element.style.getPropertyValue('--size');
      element.style.setProperty('--size', String(from));
      element.getBoundingClientRect(); // fixa o tamanho inicial antes da transição
      element.style.setProperty('--size', target);
    }
  }
}

const animated = (container: HTMLElement) =>
  container.querySelectorAll<HTMLElement>('[data-cents], [data-size]');

function read(container: HTMLElement): Map<string, number> {
  const values = new Map<string, number>();
  for (const { dataset } of animated(container)) {
    values.set(dataset.key ?? '', Number(dataset.cents ?? dataset.size));
  }
  return values;
}

function countUp(element: HTMLElement, from: number, to: number): void {
  if (from === to) return;
  const start = performance.now();
  const step = (now: number) => {
    const progress = Math.min(Math.max((now - start) / DURATION, 0), 1);
    const eased = 1 - (1 - progress) ** 3;
    element.textContent = formatBRL(Math.round(from + (to - from) * eased));
    if (progress < 1 && element.isConnected) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
