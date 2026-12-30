export interface PaymentGatewayConfig {
  region: string;
  timeoutMs: number;
  retries: number;
}

export const defaultConfig: PaymentGatewayConfig = {
  region: "ap-northeast-2",
  timeoutMs: 3000,
  retries: 2,
};
