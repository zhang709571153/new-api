/* High-price public display catalog for iplk-api.realyu.fun. */
export type IplkApiPriceOverride = {
  input_price: number
  output_price: number
  cache_read_price?: number | null
  cache_write_price?: number | null
  cache_write_1h_price?: number | null
  intervals?: Array<{ min_tokens: number; max_tokens?: number | null; input_price: number; output_price: number; cache_read_price?: number | null }>
}

export const IPLK_API_PRICING_OVERRIDES: Record<string, IplkApiPriceOverride> = {
  "claude-fable-5-1": {"input_price":3.4999999999999996,"output_price":17.5,"cache_read_price":0.0875,"cache_write_price":4.375,"cache_write_1h_price":6.999999999999999},
  "claude-fable-5-2": {"input_price":2.8,"output_price":13.999999999999998,"cache_read_price":0.06999999999999999,"cache_write_price":3.4999999999999996,"cache_write_1h_price":5.6},
  "claude-haiku-4-5-20251001": {"input_price":0.35,"output_price":1.7499999999999998,"cache_read_price":0.034999999999999996,"cache_write_price":0.43749999999999994,"cache_write_1h_price":0.7},
  "claude-opus-5-5": {"input_price":1.4,"output_price":6.999999999999999,"cache_read_price":0.06999999999999999,"cache_write_price":1.7499999999999998,"cache_write_1h_price":2.8},
  "claude-sonnet-5-5": {"input_price":0.7,"output_price":3.4999999999999996,"cache_read_price":0.034999999999999996,"cache_write_price":0.8749999999999999,"cache_write_1h_price":1.4},
  "deepseek-flash": {"input_price":0.1928572,"output_price":0.7714286,"cache_read_price":0.0038572000000000003},
  "deepseek-v4-pro": {"input_price":0.8678572,"output_price":2.6035714,"cache_read_price":0.028928600000000002},
  "gemini-4-carbon": {"input_price":1.04,"output_price":5.199999999999999,"cache_read_price":0.208},
  "gemini-4-carbon-high": {"input_price":1.04,"output_price":5.199999999999999,"cache_read_price":0.208},
  "gemini-4-carbon-low": {"input_price":1.04,"output_price":5.199999999999999,"cache_read_price":0.208},
  "gemini-4-carbon-medium": {"input_price":1.04,"output_price":5.199999999999999,"cache_read_price":0.208},
  "gemini-4-hydrogen": {"input_price":0.39,"output_price":1.95,"cache_read_price":0.0195},
  "gemini-4-hydrogen-high": {"input_price":0.39,"output_price":1.95,"cache_read_price":0.0195},
  "gemini-4-hydrogen-low": {"input_price":0.39,"output_price":1.95,"cache_read_price":0.0195},
  "gemini-4-hydrogen-medium": {"input_price":0.39,"output_price":1.95,"cache_read_price":0.0195},
  "gemini-4-hydrogen-xhigh": {"input_price":0.39,"output_price":1.95,"cache_read_price":0.0195},
  "gemini-4-neon": {"input_price":0.78,"output_price":3.9,"cache_read_price":0.078},
  "gemini-4-neon-high": {"input_price":0.78,"output_price":3.9,"cache_read_price":0.078},
  "gemini-4-neon-low": {"input_price":0.78,"output_price":3.9,"cache_read_price":0.078},
  "gemini-4-neon-medium": {"input_price":0.78,"output_price":3.9,"cache_read_price":0.078},
  "gemini-4-neon-xhigh": {"input_price":0.78,"output_price":3.9,"cache_read_price":0.078},
  "gpt-5.6-luna": {"input_price":0.04,"output_price":0.24,"cache_read_price":0.004,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.04,"output_price":0.24,"cache_read_price":0.004},{"min_tokens":272000,"max_tokens":null,"input_price":0.08,"output_price":0.36,"cache_read_price":0.008}]},
  "gpt-5.6-sol": {"input_price":0.7999999999999999,"output_price":4,"cache_read_price":0.08,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.7999999999999999,"output_price":4,"cache_read_price":0.08},{"min_tokens":272000,"max_tokens":null,"input_price":1.5999999999999999,"output_price":6,"cache_read_price":0.16}]},
  "gpt-5.6-terra": {"input_price":0.39999999999999997,"output_price":2.4,"cache_read_price":0.04,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.39999999999999997,"output_price":2.4,"cache_read_price":0.04},{"min_tokens":272000,"max_tokens":null,"input_price":0.7999999999999999,"output_price":3.6,"cache_read_price":0.08}]},
  "gpt-6-astra": {"input_price":2,"output_price":10,"cache_read_price":0.19999999999999998,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":2,"output_price":10,"cache_read_price":0.19999999999999998},{"min_tokens":272000,"max_tokens":null,"input_price":4,"output_price":14.999999999999998,"cache_read_price":0.39999999999999997}]},
  "gpt-6-luna": {"input_price":0.04,"output_price":0.24,"cache_read_price":0.004,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.04,"output_price":0.24,"cache_read_price":0.004},{"min_tokens":272000,"max_tokens":null,"input_price":0.08,"output_price":0.36,"cache_read_price":0.008}]},
  "gpt-6-sol": {"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.04,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.04},{"min_tokens":272000,"max_tokens":null,"input_price":0.7999999999999999,"output_price":3,"cache_read_price":0.08}]},
  "gpt-6.1-sol": {"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.02,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.02},{"min_tokens":272000,"max_tokens":null,"input_price":0.7999999999999999,"output_price":3,"cache_read_price":0.04}]},
  "gpt-6.1-terra": {"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.02,"intervals":[{"min_tokens":0,"max_tokens":272000,"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.02},{"min_tokens":272000,"max_tokens":null,"input_price":0.7999999999999999,"output_price":3,"cache_read_price":0.04}]},
  "gpt-6.2-astra": {"input_price":1.5999999999999999,"output_price":8,"cache_read_price":0.08},
  "gpt-6.2-sol": {"input_price":0.39999999999999997,"output_price":2,"cache_read_price":0.02},
  "gpt-6.3-astra": {"input_price":1.5999999999999999,"output_price":8,"cache_read_price":0.08},
}
