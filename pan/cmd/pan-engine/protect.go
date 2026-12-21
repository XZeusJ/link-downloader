package main

import (
	"encoding/hex"
	"errors"
	"io"
	"os"
	"runtime"
	"strconv"

	"pandl/internal/account"
)

// keyProtectorFromEnv 没有设置密钥时只有 Windows 能用本机 DPAPI。
func keyProtectorFromEnv() (account.Protector, error) {
	if fd := os.Getenv("PAN_ENGINE_KEY_FD"); runtime.GOOS == "darwin" && fd != "" {
		os.Unsetenv("PAN_ENGINE_KEY_FD")
		return keyProtectorFromFD(fd)
	}
	s := os.Getenv("PAN_ENGINE_KEY")
	if s == "" {
		if account.DefaultProtector() == nil {
			return nil, errors.New("未取得账号加密密钥")
		}
		return nil, nil
	}
	os.Unsetenv("PAN_ENGINE_KEY")
	key, err := hex.DecodeString(s)
	if err != nil || len(key) != 32 {
		return nil, errors.New("PAN_ENGINE_KEY 格式不对")
	}
	return account.NewKeyProtector(key)
}

// macOS 外壳通过专用管道传递密钥，避免把密钥放在启动参数或环境中。
func keyProtectorFromFD(value string) (account.Protector, error) {
	fd, err := strconv.Atoi(value)
	if err != nil || fd < 3 {
		return nil, errors.New("网盘密钥管道无效")
	}
	f := os.NewFile(uintptr(fd), "pan-key")
	if f == nil {
		return nil, errors.New("无法打开网盘密钥管道")
	}
	defer f.Close()
	key, err := io.ReadAll(io.LimitReader(f, 33))
	if err != nil || len(key) != 32 {
		return nil, errors.New("网盘密钥长度不对")
	}
	defer clear(key)
	return account.NewKeyProtector(key)
}
