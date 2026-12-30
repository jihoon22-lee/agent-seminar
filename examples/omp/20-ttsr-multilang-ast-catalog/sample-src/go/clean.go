package service

import "fmt"

// Clean Go sample: comments and string literals mention panic("boom"),
// but real control flow returns explicit errors.

const PolicyHint = `Do not call panic("fatal") inside request handlers`

func LoadConfig(path string) (string, error) {
	if path == "" {
		return "", fmt.Errorf("config path is required")
	}
	return path, nil
}
