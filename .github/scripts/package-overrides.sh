pkgrel+=.v3

lint_pkgrel() {
  check_pkgrel "${pkgrel%.v3}"
}
