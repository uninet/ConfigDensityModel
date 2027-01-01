export function alternateZhPath(pathname: string): string {
  const p = pathname.replace(/\/+$/, "") || "/"
  if (!p.startsWith("/en")) return p
  if (p === "/en") return "/"
  if (p === "/en/rankings") return "/rankings"
  if (p === "/en/method") return "/method"
  if (p.startsWith("/en/cars/")) return p.slice(3)
  return "/"
}

export function alternateEnPath(pathname: string): string {
  const p = pathname.replace(/\/+$/, "") || "/"
  if (p === "/") return "/en"
  if (p === "/rankings") return "/en/rankings"
  if (p === "/method") return "/en/method"
  if (p.startsWith("/cars/")) return `/en${p}`
  return "/en"
}

