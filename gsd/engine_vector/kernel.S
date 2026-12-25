    .section .rodata
    .align 64
.Liota:
    .long 0,16,1,17,2,18,3,19,4,20,5,21,6,22,7,23
.Liota_high:
    .long 8,24,9,25,10,26,11,27,12,28,13,29,14,30,15,31
.Lupper:
    .long 0x80000000
.Lone:
    .long 1
.Lmatrix:
    .long 0x9908b0df
.Lmask_b:
    .long 0x9d2c5680
.Lmask_c:
    .long 0xefc60000
    .align 8
.Lsign:
    .quad 0x8000000000000000
.Ltwo26:
    .double 67108864.0
.Linv53:
    .double 1.1102230246251565e-16
.Ltiny:
    .double 1e-300
.Lbits_to_log:
    .double 1.539095918623324e-16
.Lbias_low:
    .double 709.0895657138242
.Lbias_high:
    .double 709.0298985
.Lfloor:
    .double -36.8

    .text

    .macro TWIST_BLOCK middle, mask
    vmovdqu32 (%rdi,%rax,4), %zmm16
    vmovdqu32 4(%rdi,%rax,4), %zmm17
    vptestmd %zmm29, %zmm17, %k1
    vpternlogd $0xe4, %zmm30, %zmm17, %zmm16
    vpsrld $1, %zmm16, %zmm16
    vmovdqa32 %zmm28, %zmm18{%k1}{z}
    vpternlogd $0x96, \middle(%rdi,%rax,4), %zmm18, %zmm16
    .ifb \mask
    vmovdqu32 %zmm16, (%rdi,%rax,4)
    .else
    vmovdqu32 %zmm16, (%rdi,%rax,4){\mask}
    .endif
    .endm

    .globl gsd_v_refill
    .hidden gsd_v_refill
    .type gsd_v_refill, @function
    .align 64
gsd_v_refill:
    vpbroadcastd .Lupper(%rip), %zmm30
    vpbroadcastd .Lone(%rip), %zmm29
    vpbroadcastd .Lmatrix(%rip), %zmm28
    xorl %eax, %eax
1:
    TWIST_BLOCK 1588
    addl $16, %eax
    cmpl $224, %eax
    jb 1b
    movl $7, %ecx
    kmovw %ecx, %k2
    TWIST_BLOCK 1588, %k2
    movl $227, %eax
2:
    TWIST_BLOCK -908
    addl $16, %eax
    cmpl $611, %eax
    jb 2b
    movl $0xfff, %ecx
    kmovw %ecx, %k2
    TWIST_BLOCK -908, %k2
    movl 2492(%rdi), %eax
    movl (%rdi), %edx
    andl $0x80000000, %eax
    movl %edx, %ecx
    andl $0x7fffffff, %ecx
    orl %ecx, %eax
    shrl $1, %eax
    andl $1, %edx
    negl %edx
    andl $0x9908b0df, %edx
    xorl %edx, %eax
    xorl 1584(%rdi), %eax
    movl %eax, 2492(%rdi)
    movq $0, 2496(%rdi)
    .globl gsd_v_temper
    .hidden gsd_v_temper
    .type gsd_v_temper, @function
gsd_v_temper:
    vpbroadcastd .Lmask_b(%rip), %zmm30
    vpbroadcastd .Lmask_c(%rip), %zmm29
    xorl %eax, %eax
3:
    vmovdqu32 (%rdi,%rax), %zmm16
    vpsrld $11, %zmm16, %zmm17
    vpxord %zmm17, %zmm16, %zmm16
    vpslld $7, %zmm16, %zmm17
    vpternlogd $0x78, %zmm30, %zmm17, %zmm16
    vpslld $15, %zmm16, %zmm17
    vpternlogd $0x78, %zmm29, %zmm17, %zmm16
    vpsrld $18, %zmm16, %zmm17
    vpxord %zmm17, %zmm16, %zmm16
    vmovdqa32 %zmm16, 2560(%rdi,%rax)
    addl $64, %eax
    cmpl $2496, %eax
    jb 3b
    vpternlogd $0xff, %zmm16, %zmm16, %zmm16
    vmovdqa32 %zmm16, 5056(%rdi)
    ret
    .size gsd_v_refill, .-gsd_v_refill

    .globl gsd_v_below
    .hidden gsd_v_below
    .type gsd_v_below, @function
    .align 64
gsd_v_below:
    lzcntl %esi, %r8d
    movq 2496(%rdi), %rax
    shlxl %r8d, %esi, %ecx
    cmpl $0xd8000000, %ecx
    jb 30f
31:
    movl 2560(%rdi,%rax,4), %ecx
    cmpq $624, %rax
    jae 32f
    incq %rax
    shrxl %r8d, %ecx, %ecx
    cmpl %esi, %ecx
    jae 31b
    movq %rax, 2496(%rdi)
    movl %ecx, %eax
    ret
32:
    pushq %rdi
    pushq %rsi
    call gsd_v_refill
    popq %rsi
    popq %rdi
    xorl %eax, %eax
    jmp 31b
30:
    vpbroadcastd %esi, %zmm16
    vmovd %r8d, %xmm17
4:
    vmovdqu32 2560(%rdi,%rax,4), %zmm18
    vpsrld %xmm17, %zmm18, %zmm18
    vpcmpud $1, %zmm16, %zmm18, %k1
    kmovw %k1, %ecx
    testl %ecx, %ecx
    jz 5f
    tzcntl %ecx, %ecx
    addq %rcx, %rax
    movl 2560(%rdi,%rax,4), %ecx
    incq %rax
    movq %rax, 2496(%rdi)
    shrxl %r8d, %ecx, %eax
    ret
5:
    addq $16, %rax
    cmpq $624, %rax
    jb 4b
    pushq %rdi
    pushq %rsi
    call gsd_v_refill
    popq %rsi
    popq %rdi
    jmp gsd_v_below
    .size gsd_v_below, .-gsd_v_below

    .globl gsd_v_random
    .hidden gsd_v_random
    .type gsd_v_random, @function
    .align 64
gsd_v_random:
    movq 2496(%rdi), %rax
    cmpq $622, %rax
    ja 6f
    movl 2560(%rdi,%rax,4), %ecx
    movl 2564(%rdi,%rax,4), %edx
    addq $2, %rax
    movq %rax, 2496(%rdi)
    shrl $5, %ecx
    shrl $6, %edx
    shlq $26, %rcx
    addq %rdx, %rcx
    xorps %xmm0, %xmm0
    cvtsi2sdq %rcx, %xmm0
    mulsd .Linv53(%rip), %xmm0
    ret
6:
    pushq %rbx
    xorl %ebx, %ebx
    cmpq $623, %rax
    ja 7f
    movl 2560(%rdi,%rax,4), %ebx
    pushq %rdi
    subq $8, %rsp
    call gsd_v_refill
    addq $8, %rsp
    popq %rdi
    movl 2560(%rdi), %edx
    movq $1, 2496(%rdi)
    jmp 8f
7:
    pushq %rdi
    subq $8, %rsp
    call gsd_v_refill
    addq $8, %rsp
    popq %rdi
    movl 2560(%rdi), %ebx
    movl 2564(%rdi), %edx
    movq $2, 2496(%rdi)
8:
    movl %ebx, %ecx
    shrl $5, %ecx
    shrl $6, %edx
    shlq $26, %rcx
    addq %rdx, %rcx
    xorps %xmm0, %xmm0
    cvtsi2sdq %rcx, %xmm0
    mulsd .Linv53(%rip), %xmm0
    popq %rbx
    ret
    .size gsd_v_random, .-gsd_v_random

    .globl gsd_v_accept
    .hidden gsd_v_accept
    .type gsd_v_accept, @function
    .align 64
gsd_v_accept:
    subq $24, %rsp
    movsd .Lsign(%rip), %xmm3
    xorpd %xmm3, %xmm0
    mulsd %xmm1, %xmm0
    addsd %xmm2, %xmm0
    movsd %xmm0, 8(%rsp)
    call gsd_v_random
    movsd 8(%rsp), %xmm1
    movq %xmm0, %rax
    testq %rax, %rax
    jz 9f
    xorps %xmm2, %xmm2
    cvtsi2sdq %rax, %xmm2
    mulsd .Lbits_to_log(%rip), %xmm2
    movapd %xmm2, %xmm3
    subsd .Lbias_low(%rip), %xmm2
    subsd .Lbias_high(%rip), %xmm3
    xorl %eax, %eax
    xorl %ecx, %ecx
    ucomisd %xmm2, %xmm1
    seta %al
    ucomisd %xmm3, %xmm1
    seta %cl
    cmpl %eax, %ecx
    jne 9f
    addq $24, %rsp
    ret
9:
    addsd .Ltiny(%rip), %xmm0
    call log@PLT
    movsd 8(%rsp), %xmm1
    xorl %eax, %eax
    ucomisd %xmm0, %xmm1
    seta %al
    addq $24, %rsp
    ret
    .size gsd_v_accept, .-gsd_v_accept

    .globl gsd_v_find
    .hidden gsd_v_find
    .type gsd_v_find, @function
    .align 64
gsd_v_find:
    vpbroadcastd %edx, %zmm16
    cmpl $16, %esi
    ja 12f
    movl $-1, %eax
    bzhil %esi, %eax, %ecx
    kmovw %ecx, %k1
    vpcmpeqd (%rdi), %zmm16, %k2{%k1}
    kmovw %k2, %ecx
    tzcntl %ecx, %edx
    testl %ecx, %ecx
    cmovnzl %edx, %eax
    cltq
    ret
12:
    xorl %eax, %eax
13:
    vpcmpeqd (%rdi,%rax,4), %zmm16, %k2
    kortestw %k2, %k2
    jnz 14f
    addl $16, %eax
    subl $16, %esi
    cmpl $16, %esi
    ja 13b
    movl $-1, %ecx
    bzhil %esi, %ecx, %ecx
    kmovw %ecx, %k1
    vpcmpeqd (%rdi,%rax,4), %zmm16, %k2{%k1}
    kortestw %k2, %k2
    jz 15f
14:
    kmovw %k2, %ecx
    tzcntl %ecx, %ecx
    addq %rcx, %rax
    ret
15:
    movq $-1, %rax
    ret
    .size gsd_v_find, .-gsd_v_find

    .globl gsd_v_paths
    .hidden gsd_v_paths
    .type gsd_v_paths, @function
    .align 64
gsd_v_paths:
    pushq %rbx
    pushq %rbp
    pushq %r12
    pushq %r13
    pushq %r14
    movq 48(%rsp), %rbx
    movq %rbx, %r12
    leaq (%r8,%r9,4), %r8
    negq %r9
    vmovdqa32 .Liota(%rip), %zmm26
    vmovdqa32 .Liota_high(%rip), %zmm27
    leaq (%rsi,%rdx,4), %rdx
16:
    cmpq %rdx, %rsi
    jae 21f
    movl (%rsi), %eax
    addq $4, %rsi
    cmpl %ecx, %eax
    je 16b
    vpbroadcastd %eax, %zmm18
    leaq (%rax,%rax,2), %rax
    movq (%rdi,%rax,8), %r10
    movl 16(%rdi,%rax,8), %r11d
17:
    movl $-1, %eax
    bzhil %r11d, %eax, %eax
    cmpl $16, %r11d
    jb 18f
    movl $0xffff, %eax
18:
    kmovw %eax, %k1
    vmovdqu32 (%r10), %zmm16{%k1}{z}
    kxorw %k2, %k2, %k2
    movq %r9, %rax
19:
    vpcmpeqd (%r8,%rax,4){1to16}, %zmm16, %k3
    korw %k3, %k2, %k2
    incq %rax
    jnz 19b
    kandw %k1, %k2, %k2
    vpcompressd %zmm16, %zmm17{%k2}{z}
    kmovw %k2, %eax
    popcntl %eax, %eax
    vmovdqa32 %zmm18, %zmm19
    vpermt2d %zmm17, %zmm26, %zmm19
    vmovdqu32 %zmm19, (%rbx)
    cmpl $8, %eax
    ja 22f
20:
    leaq (%rbx,%rax,8), %rbx
    addq $64, %r10
    subl $16, %r11d
    ja 17b
    jmp 16b
22:
    vmovdqa32 %zmm18, %zmm19
    vpermt2d %zmm17, %zmm27, %zmm19
    vmovdqu32 %zmm19, 64(%rbx)
    jmp 20b
21:
    movq %rbx, %rax
    subq %r12, %rax
    shrq $3, %rax
    popq %r14
    popq %r13
    popq %r12
    popq %rbp
    popq %rbx
    ret
    .size gsd_v_paths, .-gsd_v_paths

    .macro FILTER_BUILD
    vpxord %zmm16, %zmm16, %zmm16
    vmovdqa32 %zmm16, (%rsp)
    vmovdqa32 %zmm16, 64(%rsp)
    xorl %eax, %eax
33:
    movl (%r8,%rax,4), %r10d
    movl %r10d, %r11d
    shrl $10, %r11d
    xorl %r11d, %r10d
    movl $1, %r11d
    shlxl %r10d, %r11d, %r11d
    shrl $5, %r10d
    andl $31, %r10d
    orl %r11d, (%rsp,%r10,4)
    incq %rax
    cmpq %r9, %rax
    jb 33b
    vmovdqa32 (%rsp), %zmm28
    vmovdqa32 64(%rsp), %zmm29
    vpbroadcastd .Lone(%rip), %zmm27
    movl $-1, %eax
    bzhil %r9d, %eax, %eax
    kmovw %eax, %k4
    vmovdqu32 (%r8), %zmm30{%k4}{z}
    shrl $16, %eax
    kmovw %eax, %k5
    vmovdqu32 64(%r8), %zmm31{%k5}{z}
    .endm

    .macro FILTER_BLOCK
    vpsrld $10, %zmm16, %zmm17
    vpxord %zmm16, %zmm17, %zmm17
    vpsrld $5, %zmm17, %zmm19
    vpermi2d %zmm29, %zmm28, %zmm19
    vprorvd %zmm17, %zmm19, %zmm19
    vptestmd %zmm27, %zmm19, %k2{%k1}
    .endm

    .globl gsd_v_paths_wide
    .hidden gsd_v_paths_wide
    .type gsd_v_paths_wide, @function
    .align 64
gsd_v_paths_wide:
    pushq %rbp
    movq %rsp, %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    andq $-64, %rsp
    subq $128, %rsp
    movq 16(%rbp), %rbx
    movq 24(%rbp), %r13
    movq 32(%rbp), %r14
    FILTER_BUILD
    xorl %r12d, %r12d
    leaq (%rsi,%rdx,4), %rdx
34:
    cmpq %rdx, %rsi
    jae 38f
    movl (%rsi), %eax
    addq $4, %rsi
    cmpl %ecx, %eax
    je 34b
    vpbroadcastd %eax, %zmm18
    leaq (%rax,%rax,2), %rax
    movq (%rdi,%rax,8), %r10
    movl 16(%rdi,%rax,8), %r11d
35:
    movl $16, %eax
    cmpl %eax, %r11d
    cmovbl %r11d, %eax
    movl $-1, %r9d
    bzhil %eax, %r9d, %eax
    kmovw %eax, %k1
    vmovdqu32 (%r10), %zmm16{%k1}{z}
    FILTER_BLOCK
    vpcompressd %zmm16, %zmm16{%k2}{z}
    kmovw %k2, %eax
    popcntl %eax, %eax
    vmovdqu32 %zmm18, (%r13,%r12,4)
    vmovdqu32 %zmm16, (%r14,%r12,4)
    addq %rax, %r12
    addq $64, %r10
    subl $16, %r11d
    ja 35b
    jmp 34b
38:
    xorl %eax, %eax
    xorl %ecx, %ecx
    testq %r12, %r12
    jz 40f
39:
    vpbroadcastd (%r14,%rcx,4), %zmm16
    vpcmpeqd %zmm30, %zmm16, %k1{%k4}
    vpcmpeqd %zmm31, %zmm16, %k2{%k5}
    movl (%r13,%rcx,4), %edx
    movl (%r14,%rcx,4), %esi
    movl %edx, (%rbx,%rax,8)
    movl %esi, 4(%rbx,%rax,8)
    xorl %edx, %edx
    kortestw %k1, %k2
    setnz %dl
    addq %rdx, %rax
    incq %rcx
    cmpq %r12, %rcx
    jb 39b
40:
    leaq -32(%rbp), %rsp
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret
    .size gsd_v_paths_wide, .-gsd_v_paths_wide

    .globl gsd_v_common
    .hidden gsd_v_common
    .type gsd_v_common, @function
    .align 64
gsd_v_common:
    xorl %eax, %eax
    testl %esi, %esi
    jz 44f
    movl %esi, %esi
    leaq (%rdi,%rsi,4), %rdi
    negq %rsi
    testl %ecx, %ecx
    jz 44f
41:
    movl $16, %r9d
    cmpl %r9d, %ecx
    cmovbl %ecx, %r9d
    movl $-1, %r10d
    bzhil %r9d, %r10d, %r9d
    kmovw %r9d, %k1
    vmovdqu32 (%rdx), %zmm16{%k1}{z}
    kxorw %k2, %k2, %k2
    movq %rsi, %r9
42:
    vpcmpeqd (%rdi,%r9,4){1to16}, %zmm16, %k3
    korw %k3, %k2, %k2
    incq %r9
    jnz 42b
    kandw %k1, %k2, %k2
    vpcompressd %zmm16, %zmm17{%k2}{z}
    kmovw %k2, %r9d
    popcntl %r9d, %r9d
    vmovdqu32 %zmm17, (%r8,%rax,4)
    addq %r9, %rax
    addq $64, %rdx
    subl $16, %ecx
    ja 41b
44:
    ret
    .size gsd_v_common, .-gsd_v_common

    .globl gsd_v_pentagons
    .hidden gsd_v_pentagons
    .type gsd_v_pentagons, @function
    .align 64
gsd_v_pentagons:
    pushq %rbp
    movq %rsp, %rbp
    pushq %rbx
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    subq $8, %rsp
    andq $-64, %rsp
    subq $128, %rsp
    movq %r9, %r13
    movq 16(%rbp), %r14
    movl %edx, %r15d
    movq %r8, %r9
    movq %rcx, %r8
    movl %esi, %ecx
    FILTER_BUILD
    xorl %r12d, %r12d
    leaq (%rcx,%rcx,2), %rax
    leaq (%rdi,%rax,8), %rax
    movq (%rax), %rsi
    movl 16(%rax), %edx
    leaq (%rsi,%rdx,4), %rdx
45:
    cmpq %rdx, %rsi
    jae 49f
    movl (%rsi), %eax
    addq $4, %rsi
    cmpl %r15d, %eax
    je 45b
    vpbroadcastd %eax, %zmm18
    leaq (%rax,%rax,2), %rax
    movq (%rdi,%rax,8), %r8
    movl 16(%rdi,%rax,8), %r9d
    leaq (%r8,%r9,4), %r9
46:
    cmpq %r9, %r8
    jae 45b
    movl (%r8), %eax
    addq $4, %r8
    cmpl %ecx, %eax
    je 46b
    cmpl %r15d, %eax
    je 46b
    vpbroadcastd %eax, %zmm21
    leaq (%rax,%rax,2), %rax
    movq (%rdi,%rax,8), %r10
    movl 16(%rdi,%rax,8), %r11d
47:
    movl $16, %eax
    cmpl %eax, %r11d
    cmovbl %r11d, %eax
    movl $-1, %ebx
    bzhil %eax, %ebx, %eax
    kmovw %eax, %k1
    vmovdqu32 (%r10), %zmm16{%k1}{z}
    vpcmpd $4, %zmm18, %zmm16, %k1{%k1}
    FILTER_BLOCK
    vpcompressd %zmm16, %zmm16{%k2}{z}
    kmovw %k2, %eax
    popcntl %eax, %eax
    vmovdqu32 %zmm18, (%r13,%r12,4)
    vmovdqu32 %zmm21, (%r14,%r12,4)
    movq 24(%rbp), %rbx
    vmovdqu32 %zmm16, (%rbx,%r12,4)
    addq %rax, %r12
    addq $64, %r10
    subl $16, %r11d
    ja 47b
    jmp 46b
49:
    xorl %eax, %eax
    xorl %ecx, %ecx
    movq 24(%rbp), %rbx
    testq %r12, %r12
    jz 51f
50:
    vpbroadcastd (%rbx,%rcx,4), %zmm16
    vpcmpeqd %zmm30, %zmm16, %k1{%k4}
    vpcmpeqd %zmm31, %zmm16, %k2{%k5}
    movl (%r13,%rcx,4), %edx
    movl (%r14,%rcx,4), %esi
    movl (%rbx,%rcx,4), %edi
    movl %edx, (%r13,%rax,4)
    movl %esi, (%r14,%rax,4)
    movl %edi, (%rbx,%rax,4)
    xorl %edx, %edx
    kortestw %k1, %k2
    setnz %dl
    addq %rdx, %rax
    incq %rcx
    cmpq %r12, %rcx
    jb 50b
51:
    leaq -40(%rbp), %rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbx
    popq %rbp
    ret
    .size gsd_v_pentagons, .-gsd_v_pentagons

    .globl gsd_v_peek
    .hidden gsd_v_peek
    .type gsd_v_peek, @function
    .align 64
gsd_v_peek:
    lzcntl %esi, %r8d
    vpbroadcastd %esi, %zmm16
    vmovd %r8d, %xmm17
    vmovdqu32 (%rdi), %zmm18
    vpsrld %xmm17, %zmm18, %zmm18
    vpcmpud $1, %zmm16, %zmm18, %k1
    kmovw %k1, %ecx
    orl $0x8000, %ecx
    tzcntl %ecx, %ecx
    movl (%rdi,%rcx,4), %eax
    shrxl %r8d, %eax, %eax
    leal 1(%rcx), %edx
    xorl %ecx, %ecx
    cmpl %esi, %eax
    cmovael %ecx, %eax
    ret
    .size gsd_v_peek, .-gsd_v_peek

    .globl gsd_v_pick
    .hidden gsd_v_pick
    .type gsd_v_pick, @function
    .align 64
gsd_v_pick:
    movl $-1, %eax
    bzhil %esi, %eax, %eax
    kmovw %eax, %k1
    vmovdqu32 (%rdi), %zmm16{%k1}{z}
    movl %esi, %esi
    xorl %r8d, %r8d
    xorl %r9d, %r9d
    xorl %r10d, %r10d
60:
    vpcmpud $1, (%rdi,%r8,4){1to16}, %zmm16, %k2{%k1}
    movl (%rdi,%r8,4), %eax
    kmovw %k2, %r11d
    popcntl %r11d, %r11d
    cmpl %edx, %r11d
    cmovel %eax, %r9d
    cmpl %ecx, %r11d
    cmovel %eax, %r10d
    incq %r8
    cmpq %rsi, %r8
    jb 60b
    movl %r9d, %eax
    shlq $32, %r10
    orq %r10, %rax
    ret
    .size gsd_v_pick, .-gsd_v_pick

    .section .note.GNU-stack,"",@progbits
