import {
  ArrowDownLeft,
  ArrowUpRight,
  Banknote,
  BookOpen,
  Car,
  HeartPulse,
  House,
  Laptop,
  MonitorPlay,
  PartyPopper,
  Plane,
  Repeat,
  ShoppingCart,
  Smartphone,
  Tag,
  Trash2,
  Utensils,
  Wifi,
  createElement,
  type IconNode,
} from 'lucide';

const BY_CATEGORY: Record<string, IconNode> = {
  salario: Banknote,
  freelance: Laptop,
  moradia: House,
  aluguel: House,
  mercado: ShoppingCart,
  transporte: Car,
  restaurantes: Utensils,
  lazer: PartyPopper,
  saude: HeartPulse,
  educacao: BookOpen,
  assinaturas: MonitorPlay,
  internet: Wifi,
  eletronicos: Smartphone,
  viagem: Plane,
};

const svg = (icon: IconNode) => createElement(icon, { 'aria-hidden': 'true' }).outerHTML;

export const icons = {
  income: svg(ArrowDownLeft),
  expense: svg(ArrowUpRight),
  repeat: svg(Repeat),
  trash: svg(Trash2),
};

export function categoryIcon(category: string): string {
  const key = category.normalize('NFD').replace(/\p{M}/gu, '').trim().toLowerCase();
  return svg(BY_CATEGORY[key] ?? Tag);
}
