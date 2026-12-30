package service

// Violating Go sample: triggers no-go-panic AST rule.

func MustConnect(dsn string) {
	if dsn == "" {
		panic("database DSN cannot be empty")
	}
}
