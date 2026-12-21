package fsutil

import (
	"os"

	"golang.org/x/sys/unix"
)

// RenameNew 让 macOS 在同一个操作里检查目标和改名，文件、目录都不能覆盖。
func RenameNew(src, dst string) error {
	if err := unix.RenamexNp(src, dst, unix.RENAME_EXCL); err != nil {
		return &os.LinkError{Op: "rename", Old: src, New: dst, Err: err}
	}
	return nil
}
