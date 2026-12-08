_v3_pkgrel_suffix=.v3${V3_PKGREL:+.${V3_PKGREL}}
pkgrel+=${_v3_pkgrel_suffix}

lint_pkgrel() {
  check_pkgrel "${pkgrel%"${_v3_pkgrel_suffix}"}"
}
