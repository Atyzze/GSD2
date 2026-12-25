    .section .rodata
    .align 16
.Lupper:
    .long 0x80000000, 0x80000000, 0x80000000, 0x80000000
.Lmost:
    .long 0x7fffffff, 0x7fffffff, 0x7fffffff, 0x7fffffff
.Lmatrix:
    .long 0x9908b0df, 0x9908b0df, 0x9908b0df, 0x9908b0df
.Lmask_b:
    .long 0x9d2c5680, 0x9d2c5680, 0x9d2c5680, 0x9d2c5680
.Lmask_c:
    .long 0xefc60000, 0xefc60000, 0xefc60000, 0xefc60000
.Ltimes_a:
    .long 0xd2511f53, 0xd2511f53, 0xd2511f53, 0xd2511f53
.Ltimes_c:
    .long 0xcd9e8d57, 0xcd9e8d57, 0xcd9e8d57, 0xcd9e8d57
.Lstep_k:
    .long 0x9e3779b9, 0x9e3779b9, 0x9e3779b9, 0x9e3779b9
.Lstep_m:
    .long 0xbb67ae85, 0xbb67ae85, 0xbb67ae85, 0xbb67ae85
    .align 8
.Lsign:
    .quad 0x8000000000000000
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

    .text

    .macro TWIST_BLOCK middle
    movdqu (%rdi,%rax,4), %xmm0
    movdqu 4(%rdi,%rax,4), %xmm1
    movdqa %xmm1, %xmm2
    pslld $31, %xmm2
    psrad $31, %xmm2
    pand %xmm6, %xmm2
    pxor %xmm1, %xmm0
    pand %xmm7, %xmm0
    pxor %xmm1, %xmm0
    psrld $1, %xmm0
    pxor %xmm2, %xmm0
    movdqu \middle(%rdi,%rax,4), %xmm3
    pxor %xmm3, %xmm0
    movdqu %xmm0, (%rdi,%rax,4)
    .endm

    .macro TWIST_ONE here, next, middle
    movl \here(%rdi), %eax
    movl \next(%rdi), %edx
    andl $0x80000000, %eax
    movl %edx, %ecx
    andl $0x7fffffff, %ecx
    orl %ecx, %eax
    shrl $1, %eax
    andl $1, %edx
    negl %edx
    andl $0x9908b0df, %edx
    xorl %edx, %eax
    xorl \middle(%rdi), %eax
    movl %eax, \here(%rdi)
    .endm

    .macro UNLESS_PHILOX away
    cmpl $0x6c696870, 24(%rdi)
    jne \away
    cmpl $0x3478786f, 28(%rdi)
    jne \away
    cmpl $0x2d323378, 32(%rdi)
    jne \away
    .endm

    .macro WHOLE_PRODUCT from, times, high, low, spare
    movdqa \from, \low
    movdqa \from, \high
    psrlq $32, \high
    pmuludq \times, \low
    pmuludq \times, \high
    pshufd $0x0d, \low, \spare
    pshufd $0x08, \low, \low
    pshufd $0x08, \high, %xmm15
    punpckldq %xmm15, \low
    pshufd $0x0d, \high, \high
    punpckldq \high, \spare
    movdqa \spare, \high
    .endm

    .type gsd_philox_fill, @function
    .align 32
gsd_philox_fill:
    movdqa .Ltimes_a(%rip), %xmm6
    movdqa .Ltimes_c(%rip), %xmm7
    movq 8(%rdi), %rcx
    xorl %eax, %eax
80:
    movq %rcx, %xmm0
    leaq 1(%rcx), %rdx
    movq %rdx, %xmm8
    punpcklqdq %xmm8, %xmm0
    leaq 2(%rcx), %rdx
    movq %rdx, %xmm9
    leaq 3(%rcx), %rdx
    movq %rdx, %xmm8
    punpcklqdq %xmm8, %xmm9
    movdqa %xmm0, %xmm1
    shufps $0x88, %xmm9, %xmm0
    shufps $0xdd, %xmm9, %xmm1
    movd 16(%rdi), %xmm2
    pshufd $0, %xmm2, %xmm2
    movd 20(%rdi), %xmm3
    pshufd $0, %xmm3, %xmm3
    movd (%rdi), %xmm4
    pshufd $0, %xmm4, %xmm4
    movd 4(%rdi), %xmm5
    pshufd $0, %xmm5, %xmm5
    movl $10, %edx
81:
    WHOLE_PRODUCT %xmm0, %xmm6, %xmm8, %xmm9, %xmm12
    WHOLE_PRODUCT %xmm2, %xmm7, %xmm10, %xmm11, %xmm12
    movdqa %xmm10, %xmm0
    pxor %xmm1, %xmm0
    pxor %xmm4, %xmm0
    movdqa %xmm11, %xmm1
    movdqa %xmm8, %xmm2
    pxor %xmm3, %xmm2
    pxor %xmm5, %xmm2
    movdqa %xmm9, %xmm3
    paddd .Lstep_k(%rip), %xmm4
    paddd .Lstep_m(%rip), %xmm5
    decl %edx
    jnz 81b
    movdqa %xmm0, %xmm8
    punpckldq %xmm1, %xmm0
    punpckhdq %xmm1, %xmm8
    movdqa %xmm2, %xmm9
    punpckldq %xmm3, %xmm2
    punpckhdq %xmm3, %xmm9
    movdqa %xmm0, %xmm10
    punpcklqdq %xmm2, %xmm0
    punpckhqdq %xmm2, %xmm10
    movdqa %xmm8, %xmm11
    punpcklqdq %xmm9, %xmm8
    punpckhqdq %xmm9, %xmm11
    movdqu %xmm0, 2560(%rdi,%rax)
    movdqu %xmm10, 2576(%rdi,%rax)
    movdqu %xmm8, 2592(%rdi,%rax)
    movdqu %xmm11, 2608(%rdi,%rax)
    addq $4, %rcx
    addl $64, %eax
    cmpl $2496, %eax
    jb 80b
    pcmpeqd %xmm0, %xmm0
    movdqu %xmm0, 5056(%rdi)
    movdqu %xmm0, 5072(%rdi)
    movdqu %xmm0, 5088(%rdi)
    movdqu %xmm0, 5104(%rdi)
    ret
    .size gsd_philox_fill, .-gsd_philox_fill

    .globl gsd_v_refill
    .hidden gsd_v_refill
    .type gsd_v_refill, @function
    .align 32
gsd_v_refill:
    UNLESS_PHILOX 82f
    addq $156, 8(%rdi)
    movq $0, 2496(%rdi)
    jmp gsd_philox_fill
82:
    movdqa .Lupper(%rip), %xmm7
    movdqa .Lmatrix(%rip), %xmm6
    xorl %eax, %eax
1:
    TWIST_BLOCK 1588
    addl $4, %eax
    cmpl $224, %eax
    jb 1b
    TWIST_ONE 896, 900, 2484
    TWIST_ONE 900, 904, 2488
    TWIST_ONE 904, 908, 2492
    movl $227, %eax
2:
    TWIST_BLOCK -908
    addl $4, %eax
    cmpl $623, %eax
    jb 2b
    TWIST_ONE 2492, 0, 1584
    movq $0, 2496(%rdi)
    .globl gsd_v_temper
    .hidden gsd_v_temper
    .type gsd_v_temper, @function
gsd_v_temper:
    UNLESS_PHILOX 83f
    jmp gsd_philox_fill
83:
    movdqa .Lmask_b(%rip), %xmm7
    movdqa .Lmask_c(%rip), %xmm6
    xorl %eax, %eax
3:
    movdqu (%rdi,%rax), %xmm0
    movdqa %xmm0, %xmm1
    psrld $11, %xmm1
    pxor %xmm1, %xmm0
    movdqa %xmm0, %xmm1
    pslld $7, %xmm1
    pand %xmm7, %xmm1
    pxor %xmm1, %xmm0
    movdqa %xmm0, %xmm1
    pslld $15, %xmm1
    pand %xmm6, %xmm1
    pxor %xmm1, %xmm0
    movdqa %xmm0, %xmm1
    psrld $18, %xmm1
    pxor %xmm1, %xmm0
    movdqu %xmm0, 2560(%rdi,%rax)
    addl $16, %eax
    cmpl $2496, %eax
    jb 3b
    pcmpeqd %xmm0, %xmm0
    movdqu %xmm0, 5056(%rdi)
    movdqu %xmm0, 5072(%rdi)
    movdqu %xmm0, 5088(%rdi)
    movdqu %xmm0, 5104(%rdi)
    ret
    .size gsd_v_refill, .-gsd_v_refill

    .globl gsd_v_below
    .hidden gsd_v_below
    .type gsd_v_below, @function
    .align 32
gsd_v_below:
    bsrl %esi, %ecx
    xorl $31, %ecx
    movd %ecx, %xmm3
    movd %esi, %xmm4
    pshufd $0, %xmm4, %xmm4
    movdqa .Lupper(%rip), %xmm5
    pxor %xmm5, %xmm4
    movq 2496(%rdi), %rax
4:
    cmpq $624, %rax
    jae 6f
    movdqu 2560(%rdi,%rax,4), %xmm0
    psrld %xmm3, %xmm0
    pxor %xmm5, %xmm0
    movdqa %xmm4, %xmm1
    pcmpgtd %xmm0, %xmm1
    movmskps %xmm1, %edx
    testl %edx, %edx
    jz 5f
    bsfl %edx, %edx
    addq %rdx, %rax
    movl 2560(%rdi,%rax,4), %edx
    incq %rax
    movq %rax, 2496(%rdi)
    shrl %cl, %edx
    movl %edx, %eax
    ret
5:
    addq $4, %rax
    jmp 4b
6:
    call gsd_v_refill
    jmp gsd_v_below
    .size gsd_v_below, .-gsd_v_below

    .globl gsd_v_random
    .hidden gsd_v_random
    .type gsd_v_random, @function
    .align 32
gsd_v_random:
    movq 2496(%rdi), %rax
    cmpq $622, %rax
    ja 7f
    movl 2560(%rdi,%rax,4), %r8d
    movl 2564(%rdi,%rax,4), %edx
    addq $2, %rax
    movq %rax, 2496(%rdi)
    jmp 9f
7:
    cmpq $623, %rax
    ja 8f
    movl 2560(%rdi,%rax,4), %r8d
    call gsd_v_refill
    movl 2560(%rdi), %edx
    movq $1, 2496(%rdi)
    jmp 9f
8:
    call gsd_v_refill
    movl 2560(%rdi), %r8d
    movl 2564(%rdi), %edx
    movq $2, 2496(%rdi)
9:
    shrl $5, %r8d
    shrl $6, %edx
    shlq $26, %r8
    addq %rdx, %r8
    xorps %xmm0, %xmm0
    cvtsi2sdq %r8, %xmm0
    mulsd .Linv53(%rip), %xmm0
    ret
    .size gsd_v_random, .-gsd_v_random

    .globl gsd_v_accept
    .hidden gsd_v_accept
    .type gsd_v_accept, @function
    .align 32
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
    jz 10f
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
    jne 10f
    addq $24, %rsp
    ret
10:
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
    .align 32
gsd_v_find:
    movd %edx, %xmm0
    pshufd $0, %xmm0, %xmm0
    movl %esi, %esi
    xorl %eax, %eax
    movq %rsi, %rcx
    andq $-4, %rcx
    jz 12f
11:
    movdqu (%rdi,%rax,4), %xmm1
    pcmpeqd %xmm0, %xmm1
    movmskps %xmm1, %r8d
    testl %r8d, %r8d
    jnz 14f
    addq $4, %rax
    cmpq %rcx, %rax
    jb 11b
12:
    cmpq %rsi, %rax
    jae 13f
    cmpl %edx, (%rdi,%rax,4)
    je 15f
    incq %rax
    jmp 12b
13:
    movq $-1, %rax
    ret
14:
    bsfl %r8d, %r8d
    addq %r8, %rax
15:
    ret
    .size gsd_v_find, .-gsd_v_find

    .macro PADDED list, count, filter
    pcmpeqd %xmm7, %xmm7
    leaq 3(\count), %r11
    shrq $2, %r11
    shlq $4, %r11
    movdqa %xmm7, -16(%rsp,%r11)
    .ifnb \filter
    xorl %r12d, %r12d
    .endif
90:
    movl -4(\list,\count,4), %eax
    movl %eax, -4(%rsp,\count,4)
    .ifnb \filter
    btsq %rax, %r12
    .endif
    decq \count
    jnz 90b
    .endm

    .macro AMONG value, bytes, left
    movd \value, %xmm0
    pshufd $0, %xmm0, %xmm0
    pxor %xmm1, %xmm1
    movq \bytes, \left
91:
    movdqa -16(%rsp,\left), %xmm2
    pcmpeqd %xmm0, %xmm2
    por %xmm2, %xmm1
    subq $16, \left
    jnz 91b
    .endm

    .globl gsd_v_common
    .hidden gsd_v_common
    .type gsd_v_common, @function
    .align 32
gsd_v_common:
    testl %esi, %esi
    jz 17f
    testl %ecx, %ecx
    jz 17f
    subq $136, %rsp
    movl %esi, %esi
    movl %ecx, %ecx
    PADDED %rdi, %rsi
    movq %r11, %r9
    leaq (%rdx,%rcx,4), %rcx
    xorl %eax, %eax
16:
    movl (%rdx), %r11d
    addq $4, %rdx
    AMONG %r11d, %r9, %r10
    movl %r11d, (%r8,%rax,4)
    pmovmskb %xmm1, %r10d
    negl %r10d
    adcq $0, %rax
    cmpq %rcx, %rdx
    jb 16b
    addq $136, %rsp
    ret
17:
    xorl %eax, %eax
    ret
    .size gsd_v_common, .-gsd_v_common

    .globl gsd_v_paths
    .hidden gsd_v_paths
    .type gsd_v_paths, @function
    .globl gsd_v_paths_wide
    .hidden gsd_v_paths_wide
    .type gsd_v_paths_wide, @function
    .align 32
gsd_v_paths:
gsd_v_paths_wide:
    movq 8(%rsp), %rax
    pushq %rbx
    pushq %rbp
    pushq %r12
    pushq %r13
    pushq %r14
    subq $128, %rsp
    movq %rax, %rbx
    movq %rax, %r14
    PADDED %r8, %r9, filter
    movq %r11, %r9
    leaq (%rsi,%rdx,4), %rdx
18:
    cmpq %rdx, %rsi
    jae 21f
    movl (%rsi), %r13d
    addq $4, %rsi
    cmpl %ecx, %r13d
    je 18b
    leaq (%r13,%r13,2), %rax
    movq (%rdi,%rax,8), %r10
    movl 16(%rdi,%rax,8), %r11d
    leaq (%r10,%r11,4), %r11
19:
    cmpq %r11, %r10
    jae 18b
    movl (%r10), %eax
    addq $4, %r10
    btq %rax, %r12
    jnc 19b
    AMONG %eax, %r9, %r8
    movl %r13d, (%rbx)
    movl %eax, 4(%rbx)
    pmovmskb %xmm1, %ebp
    negl %ebp
    sbbq %rbp, %rbp
    andl $8, %ebp
    addq %rbp, %rbx
    jmp 19b
21:
    movq %rbx, %rax
    subq %r14, %rax
    shrq $3, %rax
    addq $128, %rsp
    popq %r14
    popq %r13
    popq %r12
    popq %rbp
    popq %rbx
    ret
    .size gsd_v_paths, .-gsd_v_paths
    .size gsd_v_paths_wide, .-gsd_v_paths_wide

    .globl gsd_v_pentagons
    .hidden gsd_v_pentagons
    .type gsd_v_pentagons, @function
    .align 32
gsd_v_pentagons:
    pushq %rbx
    pushq %rbp
    pushq %r12
    pushq %r13
    pushq %r14
    pushq %r15
    subq $168, %rsp
    PADDED %rcx, %r8, filter
    movq %r11, %r8
    xorl %r15d, %r15d
    movl %esi, %eax
    leaq (%rax,%rax,2), %rax
    movq (%rdi,%rax,8), %rbx
    movl 16(%rdi,%rax,8), %r10d
    leaq (%rbx,%r10,4), %r10
    movq %r10, 152(%rsp)
22:
    cmpq 152(%rsp), %rbx
    jae 25f
    movl (%rbx), %r13d
    addq $4, %rbx
    cmpl %edx, %r13d
    je 22b
    leaq (%r13,%r13,2), %rax
    movq (%rdi,%rax,8), %rbp
    movl 16(%rdi,%rax,8), %r10d
    leaq (%rbp,%r10,4), %r10
    movq %r10, 160(%rsp)
23:
    cmpq 160(%rsp), %rbp
    jae 22b
    movl (%rbp), %r14d
    addq $4, %rbp
    cmpl %esi, %r14d
    je 23b
    cmpl %edx, %r14d
    je 23b
    leaq (%r14,%r14,2), %rax
    movq (%rdi,%rax,8), %r10
    movl 16(%rdi,%rax,8), %r11d
    leaq (%r10,%r11,4), %r11
24:
    cmpq %r11, %r10
    jae 23b
    movl (%r10), %eax
    addq $4, %r10
    btq %rax, %r12
    jnc 24b
    cmpl %r13d, %eax
    je 24b
    AMONG %eax, %r8, %rcx
    pmovmskb %xmm1, %ecx
    testl %ecx, %ecx
    jz 24b
    movl %r13d, (%r9,%r15,4)
    movq 224(%rsp), %rcx
    movl %r14d, (%rcx,%r15,4)
    movq 232(%rsp), %rcx
    movl %eax, (%rcx,%r15,4)
    incq %r15
    jmp 24b
25:
    movq %r15, %rax
    addq $168, %rsp
    popq %r15
    popq %r14
    popq %r13
    popq %r12
    popq %rbp
    popq %rbx
    ret
    .size gsd_v_pentagons, .-gsd_v_pentagons

    .globl gsd_v_peek
    .hidden gsd_v_peek
    .type gsd_v_peek, @function
    .align 32
gsd_v_peek:
    bsrl %esi, %ecx
    xorl $31, %ecx
    movd %ecx, %xmm3
    movd %esi, %xmm4
    pshufd $0, %xmm4, %xmm4
    movdqa .Lupper(%rip), %xmm5
    pxor %xmm5, %xmm4
    xorl %edx, %edx
26:
    movdqu (%rdi,%rdx,4), %xmm0
    psrld %xmm3, %xmm0
    pxor %xmm5, %xmm0
    movdqa %xmm4, %xmm1
    pcmpgtd %xmm0, %xmm1
    movmskps %xmm1, %eax
    testl %eax, %eax
    jnz 27f
    addl $4, %edx
    cmpl $16, %edx
    jb 26b
    xorl %eax, %eax
    ret
27:
    bsfl %eax, %eax
    addl %eax, %edx
    movl (%rdi,%rdx,4), %eax
    shrl %cl, %eax
    incl %edx
    ret
    .size gsd_v_peek, .-gsd_v_peek

    .globl gsd_v_pick
    .hidden gsd_v_pick
    .type gsd_v_pick, @function
    .align 32
gsd_v_pick:
    subq $136, %rsp
    movl %esi, %esi
    leaq 3(%rsi), %r9
    shrq $2, %r9
    shlq $4, %r9
    movdqa .Lmost(%rip), %xmm7
    movdqa %xmm7, -16(%rsp,%r9)
    movq %rsi, %r8
28:
    movl -4(%rdi,%r8,4), %eax
    xorl $0x80000000, %eax
    movl %eax, -4(%rsp,%r8,4)
    decq %r8
    jnz 28b
    xorl %r10d, %r10d
    xorl %r11d, %r11d
29:
    movd (%rsp,%r8,4), %xmm0
    pshufd $0, %xmm0, %xmm0
    pxor %xmm1, %xmm1
    movq %r9, %rax
30:
    movdqa %xmm0, %xmm2
    pcmpgtd -16(%rsp,%rax), %xmm2
    psubd %xmm2, %xmm1
    subq $16, %rax
    jnz 30b
    pshufd $0x4e, %xmm1, %xmm2
    paddd %xmm2, %xmm1
    pshufd $0xb1, %xmm1, %xmm2
    paddd %xmm2, %xmm1
    movd %xmm1, %eax
    cmpl %edx, %eax
    cmovel (%rdi,%r8,4), %r10d
    cmpl %ecx, %eax
    cmovel (%rdi,%r8,4), %r11d
    incq %r8
    cmpq %rsi, %r8
    jb 29b
    movl %r10d, %eax
    shlq $32, %r11
    orq %r11, %rax
    addq $136, %rsp
    ret
    .size gsd_v_pick, .-gsd_v_pick

    .section .note.GNU-stack,"",@progbits
