package main

import (
	"os"
	"strconv"
	"testing"

	"golang.org/x/sys/unix"
)

func TestKeyPipe(t *testing.T) {
	for _, size := range []int{0, 31, 32, 33} {
		r, w, err := os.Pipe()
		if err != nil {
			t.Fatal(err)
		}
		if _, err = w.Write(make([]byte, size)); err != nil {
			t.Fatal(err)
		}
		w.Close()
		fd, err := unix.Dup(int(r.Fd()))
		r.Close()
		if err != nil {
			t.Fatal(err)
		}
		p, err := keyProtectorFromFD(strconv.Itoa(fd))
		if (err == nil && p != nil) != (size == 32) {
			t.Fatalf("密钥长度 %d，错误 %v", size, err)
		}
	}
	for _, bad := range []string{"bad", "-1", "0", "1", "2"} {
		if _, err := keyProtectorFromFD(bad); err == nil {
			t.Fatal("描述符未校验")
		}
	}
}
