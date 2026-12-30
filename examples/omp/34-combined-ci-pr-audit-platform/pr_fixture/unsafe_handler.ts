// Intentional PR AST violation fixture caught by no-unsafe-eval-ast TTSR rule
export function runDynamicExpression(expr: string): unknown {
  return eval(expr);
}
