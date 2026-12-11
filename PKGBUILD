# Maintainer: Saeed Badrelden <you@example.com>
pkgname=hel-text-editor
pkgver=2.0.0
pkgrel=2
pkgdesc="Fast tabbed text editor for Helwan Linux with first-class Arabic support (RTL, RTF, cp1256)"
arch=('any')
url="https://github.com/helwan-linux/helEditor"
license=('GPL3')
depends=('python' 'python-pyqt5')
makedepends=()
source=("$pkgname-$pkgver.zip::https://github.com/helwan-linux/helEditor/archive/refs/heads/main.zip")
md5sums=('SKIP')

package() {
  cd "$srcdir/helEditor-main/hel-text-editor"

  install -d "$pkgdir/opt/$pkgname"
  cp -r src assets "$pkgdir/opt/$pkgname/"
  find "$pkgdir/opt/$pkgname" -name '__pycache__' -type d -prune -exec rm -rf {} +

  # launcher in PATH:  hel-text-editor [files...]
  install -Dm755 /dev/stdin "$pkgdir/usr/bin/$pkgname" <<LAUNCHER
#!/bin/sh
exec python3 /opt/$pkgname/src/main.py "\$@"
LAUNCHER

  install -Dm644 hel-text-editor.desktop "$pkgdir/usr/share/applications/$pkgname.desktop"
  install -Dm644 assets/images/splash_screen.png "$pkgdir/usr/share/pixmaps/$pkgname.png"
}
