const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

/**
 * Inverte as cores e aplica `update` de uma vez. A tela nova se abre em círculo a
 * partir de `origin`; sem suporte do navegador, a troca é direta.
 */
export async function invert(on: boolean, origin: Element, update: () => void): Promise<void> {
  const apply = () => {
    document.documentElement.classList.toggle('inverted', on);
    update();
  };
  if (!('startViewTransition' in document) || reducedMotion.matches) {
    apply();
    return;
  }
  const box = origin.getBoundingClientRect();
  const x = box.left + box.width / 2;
  const y = box.top + box.height / 2;
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  const transition = document.startViewTransition(apply);
  try {
    await transition.ready;
    document.documentElement.animate(
      { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 750, easing: 'cubic-bezier(0.6, 0, 0.2, 1)', pseudoElement: '::view-transition-new(root)' },
    );
    await transition.finished;
  } catch {
    // Com a aba em segundo plano o navegador pula a animação, mas a troca já aconteceu.
  }
}
