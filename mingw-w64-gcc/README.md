# Vendored `mingw-w64-gcc`

- Based on [GCC for Windows](https://github.com/dragon-archer/gcc-for-windows).
- Build with latest GCC snapshot (currently 17.0.0-20261227).
- Adjusted `--with-pkgversion` and `--with-bugurl` to avoid confusion.
- Defaults to `-march=x86-64-v3` instead of `-march=nocona -msahf`.

Inherited changes from [GCC for Windows's mingw variant](https://github.com/dragon-archer/gcc-for-windows/tree/main/mingw)
- Dropped `--disable-win32-registry` since it's the default in GCC 17.
- Dropped all TO-DROP patches.
  > They are already applied for GCC 17.
- Refresh `3001-fix-codeview-crashes.patch` for several GCC 17 updates.
