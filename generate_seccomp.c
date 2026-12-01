/*
 * Copyright 2026 Matthew B. Minus
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

/*
 * Axiom Meridian / Horizon — Seccomp BPF Policy Generator (generate_seccomp.c)
 *
 * Compiles a strict allowlist BPF filter (default: policy.bpf) for Bubblewrap
 * (--seccomp 3) sandboxes:
 *   - Default action: SCMP_ACT_ERRNO(EPERM)
 *   - Allows local AF_UNIX sockets for bridge_broker.py IPC
 *   - Denies AF_INET / AF_INET6 / AF_PACKET network socket creation
 *   - Permits standard Python 3.11+ interpreter, memory, threading, and file I/O syscalls
 *
 * Build:
 *   gcc -O2 -Wall -Wextra sandbox/generate_seccomp.c -lseccomp -o generate_seccomp
 *   ./generate_seccomp policy.bpf
 */

#include <errno.h>
#include <fcntl.h>
#include <seccomp.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>

static int allow_syscall(scmp_filter_ctx ctx, int syscall_nr) {
    if (syscall_nr < 0) {
        return 0; /* Syscall not present on target architecture */
    }
    int rc = seccomp_rule_add(ctx, SCMP_ACT_ALLOW, syscall_nr, 0);
    if (rc < 0 && rc != -EDOM) {
        fprintf(stderr, "seccomp_rule_add failed for syscall %d: %d\n", syscall_nr, rc);
        return rc;
    }
    return 0;
}

int main(int argc, char *argv[]) {
    const char *out_path = (argc > 1) ? argv[1] : "policy.bpf";

    /* Default deny with EPERM so Python raises PermissionError cleanly */
    scmp_filter_ctx ctx = seccomp_init(SCMP_ACT_ERRNO(EPERM));
    if (ctx == NULL) {
        fprintf(stderr, "ERROR: seccomp_init failed\n");
        return EXIT_FAILURE;
    }

    /* Core Python runtime, filesystem, memory management, signals, and threading syscalls */
    const int allowed_syscalls[] = {
        SCMP_SYS(read),
        SCMP_SYS(write),
        SCMP_SYS(open),
        SCMP_SYS(openat),
        SCMP_SYS(openat2),
        SCMP_SYS(close),
        SCMP_SYS(close_range),
        SCMP_SYS(stat),
        SCMP_SYS(fstat),
        SCMP_SYS(lstat),
        SCMP_SYS(newfstatat),
        SCMP_SYS(statx),
        SCMP_SYS(statfs),
        SCMP_SYS(fstatfs),
        SCMP_SYS(lseek),
        SCMP_SYS(pread64),
        SCMP_SYS(pwrite64),
        SCMP_SYS(readv),
        SCMP_SYS(writev),
        SCMP_SYS(access),
        SCMP_SYS(faccessat),
        SCMP_SYS(faccessat2),
        SCMP_SYS(mmap),
        SCMP_SYS(mprotect),
        SCMP_SYS(munmap),
        SCMP_SYS(mremap),
        SCMP_SYS(msync),
        SCMP_SYS(mincore),
        SCMP_SYS(madvise),
        SCMP_SYS(brk),
        SCMP_SYS(rt_sigaction),
        SCMP_SYS(rt_sigprocmask),
        SCMP_SYS(rt_sigreturn),
        SCMP_SYS(rt_sigpending),
        SCMP_SYS(rt_sigtimedwait),
        SCMP_SYS(rt_sigsuspend),
        SCMP_SYS(sigaltstack),
        SCMP_SYS(ioctl),
        SCMP_SYS(fcntl),
        SCMP_SYS(flock),
        SCMP_SYS(fsync),
        SCMP_SYS(fdatasync),
        SCMP_SYS(truncate),
        SCMP_SYS(ftruncate),
        SCMP_SYS(getdents),
        SCMP_SYS(getdents64),
        SCMP_SYS(getcwd),
        SCMP_SYS(chdir),
        SCMP_SYS(fchdir),
        SCMP_SYS(rename),
        SCMP_SYS(renameat),
        SCMP_SYS(renameat2),
        SCMP_SYS(mkdir),
        SCMP_SYS(mkdirat),
        SCMP_SYS(rmdir),
        SCMP_SYS(unlink),
        SCMP_SYS(unlinkat),
        SCMP_SYS(readlink),
        SCMP_SYS(readlinkat),
        SCMP_SYS(chmod),
        SCMP_SYS(fchmod),
        SCMP_SYS(fchmodat),
        SCMP_SYS(umask),
        SCMP_SYS(pipe),
        SCMP_SYS(pipe2),
        SCMP_SYS(dup),
        SCMP_SYS(dup2),
        SCMP_SYS(dup3),
        SCMP_SYS(poll),
        SCMP_SYS(ppoll),
        SCMP_SYS(select),
        SCMP_SYS(pselect6),
        SCMP_SYS(epoll_create),
        SCMP_SYS(epoll_create1),
        SCMP_SYS(epoll_ctl),
        SCMP_SYS(epoll_wait),
        SCMP_SYS(epoll_pwait),
        SCMP_SYS(eventfd),
        SCMP_SYS(eventfd2),
        SCMP_SYS(futex),
        SCMP_SYS(set_robust_list),
        SCMP_SYS(get_robust_list),
        SCMP_SYS(set_tid_address),
        SCMP_SYS(rseq),
        SCMP_SYS(clone),
        SCMP_SYS(clone3),
        SCMP_SYS(fork),
        SCMP_SYS(vfork),
        SCMP_SYS(execve),
        SCMP_SYS(exit),
        SCMP_SYS(exit_group),
        SCMP_SYS(wait4),
        SCMP_SYS(waitid),
        SCMP_SYS(getpid),
        SCMP_SYS(getppid),
        SCMP_SYS(gettid),
        SCMP_SYS(getuid),
        SCMP_SYS(geteuid),
        SCMP_SYS(getgid),
        SCMP_SYS(getegid),
        SCMP_SYS(getgroups),
        SCMP_SYS(getpgrp),
        SCMP_SYS(getpgid),
        SCMP_SYS(getsid),
        SCMP_SYS(uname),
        SCMP_SYS(sysinfo),
        SCMP_SYS(getrlimit),
        SCMP_SYS(prlimit64),
        SCMP_SYS(getrusage),
        SCMP_SYS(times),
        SCMP_SYS(gettimeofday),
        SCMP_SYS(clock_gettime),
        SCMP_SYS(clock_getres),
        SCMP_SYS(clock_nanosleep),
        SCMP_SYS(nanosleep),
        SCMP_SYS(sched_yield),
        SCMP_SYS(sched_getaffinity),
        SCMP_SYS(sched_setaffinity),
        SCMP_SYS(getrandom),
        SCMP_SYS(prctl),
        SCMP_SYS(arch_prctl),
        /* Local UNIX domain socket IPC operations (AF_INET/AF_INET6 blocked at socket()) */
        SCMP_SYS(bind),
        SCMP_SYS(listen),
        SCMP_SYS(accept),
        SCMP_SYS(accept4),
        SCMP_SYS(connect),
        SCMP_SYS(sendto),
        SCMP_SYS(recvfrom),
        SCMP_SYS(sendmsg),
        SCMP_SYS(recvmsg),
        SCMP_SYS(shutdown),
        SCMP_SYS(getsockname),
        SCMP_SYS(getpeername),
        SCMP_SYS(getsockopt),
        SCMP_SYS(setsockopt)
    };

    size_t count = sizeof(allowed_syscalls) / sizeof(allowed_syscalls[0]);
    for (size_t i = 0; i < count; i++) {
        if (allow_syscall(ctx, allowed_syscalls[i]) < 0) {
            seccomp_release(ctx);
            return EXIT_FAILURE;
        }
    }

    /* Permit socket() and socketpair() strictly for local AF_UNIX IPC */
    if (seccomp_rule_add(ctx, SCMP_ACT_ALLOW, SCMP_SYS(socket), 1,
                         SCMP_A0(SCMP_CMP_EQ, AF_UNIX)) < 0) {
        fprintf(stderr, "ERROR: failed adding AF_UNIX rule for socket()\n");
        seccomp_release(ctx);
        return EXIT_FAILURE;
    }

    if (seccomp_rule_add(ctx, SCMP_ACT_ALLOW, SCMP_SYS(socketpair), 1,
                         SCMP_A0(SCMP_CMP_EQ, AF_UNIX)) < 0) {
        fprintf(stderr, "ERROR: failed adding AF_UNIX rule for socketpair()\n");
        seccomp_release(ctx);
        return EXIT_FAILURE;
    }

    int fd = open(out_path, O_CREAT | O_WRONLY | O_TRUNC, 0644);
    if (fd < 0) {
        perror("ERROR: failed opening BPF output path");
        seccomp_release(ctx);
        return EXIT_FAILURE;
    }

    int rc = seccomp_export_bpf(ctx, fd);
    close(fd);
    seccomp_release(ctx);

    if (rc < 0) {
        fprintf(stderr, "ERROR: seccomp_export_bpf failed: %d\n", rc);
        return EXIT_FAILURE;
    }

    printf("[OK] Exported Axiom seccomp BPF filter -> %s\n", out_path);
    return EXIT_SUCCESS;
}