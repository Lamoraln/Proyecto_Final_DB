// Imagen por categoría. El archivo se llama como la categoría, sin tildes y en
// minúsculas: "Computadores" -> /productos/categorias/computadores.webp
export function imagenCategoria(nombre: string | null | undefined): string | null {
  if (!nombre) return null;
  const slug = nombre
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
    .trim()
    .replace(/\s+/g, '-');
  return `/productos/categorias/${slug}.webp`;
}
