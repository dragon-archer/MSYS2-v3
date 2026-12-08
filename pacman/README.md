# Vendored `pacman`

- `pacman.conf` is adjusted to add `x86-64-v3` repository
- `makepkg_mingw.d.{msys,ucrt,clang64,mingw64}.conf` are adjusted to use `-march=x86-64-v3` instead of `-march=nocona -msahf`

Other parts are in sync with [official pacman](https://github.com/msys2/MSYS2-packages/tree/master/pacman).
