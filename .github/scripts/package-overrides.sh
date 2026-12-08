pkgrel+=.v3${V3_PKGREL:+.${V3_PKGREL}}
arch=('x86_64')

check_pkgrel() {
  check_pkgver "$@"
}
