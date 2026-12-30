export interface InvoiceItem {
  sku: string;
  unitPrice: number;
  qty: number;
}

export function calculateSubtotal(items: InvoiceItem[]): number {
  return items.reduce((sum, item) => sum + item.unitPrice * item.qty, 0);
}
