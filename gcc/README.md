# Vendored `gcc`

- Based on [GCC for Windows](https://github.com/dragon-archer/gcc-for-windows).
- Added `--with-pkgversion` and `--with-bugurl` to avoid confusion.
- Defaults to `-march=x86-64-v3` instead of `-march=nocona -msahf`.

Inherited changes from [GCC for Windows's msys2 variant](https://github.com/dragon-archer/gcc-for-windows/tree/main/msys2)
- Build with latest GCC snapshot (currently 17.0.0-20261220).
- Enable `STAGE1_CFLAGS="-O2"` to speed up.
- Adjusted `pkgver` related logic to enable build from snapshot.
- Did some cleanups
- Drop `0002-add-m-no-align-vector-insn-option-for-i386.patch`
  > Has been fixed upstream in r17-4650-g4a0bca2e9e9193
- Drop `0101-Cygwin-enable-libgccjit-not-just-for-MingW.patch`
  > Has been fixed upstream in r17-5417-gfbbe6708ef01b2
- Drop `0001-Always-define-WIN32_LEAN_AND_MEAN-before-windows.h.patch`
  > Has been fixed upstream in r17-5485-g49f3e5d51a00ac
- Refresh `0008-Cygwin-__cxa-atexit.patch` for r17-6691-ga32ff1ce797ac1.
