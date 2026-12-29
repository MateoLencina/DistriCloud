import { Product } from '../catalog/catalog.models';

export type PromotionType =
  | 'TEMPORARY_PRICE'
  | 'BULK_PRICE'
  | 'BUY_X_PAY_Y'
  | 'CATEGORY_DISCOUNT'
  | 'ORDER_THRESHOLD_DISCOUNT';

export type PromotionStatus = 'ACTIVE' | 'SCHEDULED' | 'EXPIRED' | 'PAUSED';

export interface Promotion {
  id: string;
  name: string;
  promotion_type: PromotionType;
  status: PromotionStatus;
  is_active: boolean;
  start_date: string;
  end_date: string | null;
  product_id: string | null;
  product_code: string | null;
  product_name: string | null;
  product_base_price: string | null;
  category_id: string | null;
  category_name: string | null;
  promo_price: string | null;
  min_quantity: number | null;
  pack_price: string | null;
  pay_quantity: number | null;
  discount_percent: string | null;
  threshold_amount: string | null;
  notes: string | null;
  created_at: string;
}

export interface SavePromotionRequest {
  name: string;
  promotion_type: PromotionType;
  start_date: string;
  end_date: string | null;
  is_active: boolean;
  product_id: string | null;
  category_id: string | null;
  promo_price: number | null;
  min_quantity: number | null;
  pack_price: number | null;
  pay_quantity: number | null;
  discount_percent: number | null;
  threshold_amount: number | null;
  notes: string | null;
}

export interface EvaluatedLinePromotion {
  unitPrice: number;
  discountPercent: number;
  appliedLabel: string | null;
  hintLabel: string | null;
}

export function localIsoDate(ref: Date = new Date()): string {
  const y = ref.getFullYear();
  const m = String(ref.getMonth() + 1).padStart(2, '0');
  const d = String(ref.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function isPromotionEffectiveToday(promo: Promotion, todayIso = localIsoDate()): boolean {
  if (!promo.is_active || promo.status === 'PAUSED' || promo.status === 'EXPIRED') {
    return false;
  }
  if (promo.start_date > todayIso) {
    return false;
  }
  if (promo.end_date && promo.end_date < todayIso) {
    return false;
  }
  return true;
}

function round2(val: number): number {
  return Math.round((val + Number.EPSILON) * 100) / 100;
}

/**
 * Evalúa todas las promociones vigentes para un producto y cantidad dada,
 * eligiendo automáticamente la más conveniente para el cliente.
 */
export function evaluateProductLinePromotion(
  product: Product,
  quantity: number,
  promotions: Promotion[],
  todayIso = localIsoDate(),
): EvaluatedLinePromotion {
  const baseCatalogPrice = Math.max(0, Number(product.sale_price) || 0);
  const safeQty = Math.max(1, Math.trunc(Number(quantity) || 1));
  const active = promotions.filter((p) => isPromotionEffectiveToday(p, todayIso));

  // 1. Verificar si el producto tiene un Precio Oferta Temporal vigente
  let effectiveBasePrice = baseCatalogPrice;
  let tempPromo: Promotion | null = null;
  for (const p of active) {
    if (p.promotion_type === 'TEMPORARY_PRICE' && p.product_id === product.id && p.promo_price) {
      const candidate = Number(p.promo_price);
      if (candidate > 0 && (tempPromo === null || candidate < effectiveBasePrice)) {
        effectiveBasePrice = candidate;
        tempPromo = p;
      }
    }
  }

  let bestUnit = effectiveBasePrice;
  let bestDiscount = 0;
  let bestNetTotal = round2(effectiveBasePrice * safeQty);
  let bestLabel: string | null = tempPromo
    ? `🔥 Oferta $${effectiveBasePrice.toLocaleString('es-AR')}`
    : null;
  let hintLabel: string | null = null;

  // 2. Descuento por Categoría
  if (product.category_id) {
    for (const p of active) {
      if (
        p.promotion_type === 'CATEGORY_DISCOUNT' &&
        p.category_id === product.category_id &&
        p.discount_percent
      ) {
        const pct = Number(p.discount_percent);
        const net = round2(baseCatalogPrice * safeQty * (1 - pct / 100));
        if (net < bestNetTotal) {
          bestUnit = baseCatalogPrice;
          bestDiscount = round2(pct);
          bestNetTotal = net;
          bestLabel = `🏷️ ${p.name} (-${pct}%)`;
        }
      }
    }
  }

  // 3. Oferta por Bulto (ej. 12 u. x $10.000)
  for (const p of active) {
    if (
      p.promotion_type === 'BULK_PRICE' &&
      p.product_id === product.id &&
      p.min_quantity &&
      p.pack_price
    ) {
      const minQty = p.min_quantity;
      const packPrice = Number(p.pack_price);
      if (safeQty >= minQty) {
        const packs = Math.floor(safeQty / minQty);
        const loose = safeQty % minQty;
        const targetTotal = round2(packs * packPrice + loose * effectiveBasePrice);
        if (targetTotal < bestNetTotal) {
          bestUnit = round2(targetTotal / safeQty);
          bestDiscount = 0;
          bestNetTotal = round2(bestUnit * safeQty);
          bestLabel = `📦 Bulto ${minQty}u. x $${packPrice.toLocaleString('es-AR')}`;
        }
      } else if (!hintLabel) {
        hintLabel = `💡 Llevando ${minQty} u. queda a $${packPrice.toLocaleString('es-AR')}`;
      }
    }
  }

  // 4. Bonificación Llevá X y Pagá Y (ej. 6x5)
  for (const p of active) {
    if (
      p.promotion_type === 'BUY_X_PAY_Y' &&
      p.product_id === product.id &&
      p.min_quantity &&
      p.pay_quantity
    ) {
      const takeX = p.min_quantity;
      const payY = p.pay_quantity;
      if (safeQty >= takeX) {
        const freeUnits = Math.floor(safeQty / takeX) * (takeX - payY);
        const paidUnits = safeQty - freeUnits;
        const targetTotal = round2(paidUnits * effectiveBasePrice);
        if (targetTotal < bestNetTotal) {
          const exactPct = round2((freeUnits / safeQty) * 100);
          const pctCandidateTotal = round2(
            effectiveBasePrice * safeQty * (1 - exactPct / 100),
          );
          if (Math.abs(pctCandidateTotal - targetTotal) < 0.01) {
            bestUnit = effectiveBasePrice;
            bestDiscount = exactPct;
            bestNetTotal = pctCandidateTotal;
          } else {
            bestUnit = round2(targetTotal / safeQty);
            bestDiscount = 0;
            bestNetTotal = round2(bestUnit * safeQty);
          }
          bestLabel = `🎁 Promo ${takeX}x${payY} (${freeUnits} bonif.)`;
        }
      } else if (!hintLabel) {
        hintLabel = `💡 Promo disponible: ${takeX}x${payY}`;
      }
    }
  }

  return {
    unitPrice: bestUnit,
    discountPercent: bestDiscount,
    appliedLabel: bestLabel,
    hintLabel,
  };
}

/**
 * Busca la mejor promoción vigente por monto mínimo de factura (ORDER_THRESHOLD_DISCOUNT).
 */
export function evaluateOrderThresholdPromotion(
  subtotal: number,
  promotions: Promotion[],
  todayIso = localIsoDate(),
): Promotion | null {
  if (subtotal <= 0) {
    return null;
  }
  const candidates = promotions.filter(
    (p) =>
      p.promotion_type === 'ORDER_THRESHOLD_DISCOUNT' &&
      isPromotionEffectiveToday(p, todayIso) &&
      p.threshold_amount !== null &&
      p.discount_percent !== null &&
      subtotal >= Number(p.threshold_amount),
  );
  if (candidates.length === 0) {
    return null;
  }
  candidates.sort(
    (a, b) =>
      Number(b.discount_percent) - Number(a.discount_percent) ||
      Number(b.threshold_amount) - Number(a.threshold_amount),
  );
  return candidates[0];
}

export function promotionTypeLabel(type: PromotionType): string {
  const labels: Record<PromotionType, string> = {
    TEMPORARY_PRICE: '🔥 Precio Temporal',
    BULK_PRICE: '📦 Oferta por Bulto',
    BUY_X_PAY_Y: '🎁 Llevá X Pagá Y',
    CATEGORY_DISCOUNT: '🏷️ % Dto. Categoría',
    ORDER_THRESHOLD_DISCOUNT: '💰 % Dto. por Monto Factura',
  };
  return labels[type];
}

export function describePromotionRule(promo: Promotion): string {
  switch (promo.promotion_type) {
    case 'TEMPORARY_PRICE':
      return `${promo.product_code ? promo.product_code + ' - ' : ''}${promo.product_name || 'Producto'} a $${Number(promo.promo_price ?? 0).toLocaleString('es-AR')} (normal $${Number(promo.product_base_price ?? 0).toLocaleString('es-AR')})`;
    case 'BULK_PRICE':
      return `${promo.product_code ? promo.product_code + ' - ' : ''}${promo.product_name || 'Producto'}: ${promo.min_quantity} u. x $${Number(promo.pack_price ?? 0).toLocaleString('es-AR')}`;
    case 'BUY_X_PAY_Y':
      return `${promo.product_code ? promo.product_code + ' - ' : ''}${promo.product_name || 'Producto'}: Llevando ${promo.min_quantity} pagás ${promo.pay_quantity}`;
    case 'CATEGORY_DISCOUNT':
      return `${Number(promo.discount_percent ?? 0)}% OFF en categoría "${promo.category_name || 'Categoría'}"`;
    case 'ORDER_THRESHOLD_DISCOUNT':
      return `${Number(promo.discount_percent ?? 0)}% OFF en facturas desde $${Number(promo.threshold_amount ?? 0).toLocaleString('es-AR')}`;
  }
}

export function buildWhatsAppOffersMessage(
  companyName: string,
  promotions: Promotion[],
  todayIso = localIsoDate(),
): string {
  const active = promotions.filter((p) => isPromotionEffectiveToday(p, todayIso));
  if (active.length === 0) {
    return '';
  }
  const lines = [`🔥 *OFERTAS VIGENTES — ${companyName.toUpperCase()}* 🔥`, ''];
  for (const p of active) {
    const until = p.end_date ? ` _(hasta ${formatShortDate(p.end_date)})_` : '';
    lines.push(`✅ *${p.name}*: ${describePromotionRule(p)}${until}`);
  }
  lines.push('', '📲 ¡Consultanos o hacé tu pedido!');
  return lines.join('\n');
}

function formatShortDate(iso: string): string {
  const parts = iso.split('-');
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : iso;
}
